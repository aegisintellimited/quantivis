"""
QUAN-15 Phase 2: tests for app.simulation_engine.run_and_persist_simulation
-- the orchestration function that runs a real approved assessment
through Phase 1's already bit-exact-verified adapter + quantivis_core,
and persists the result as real SimulationRun/SimulationScenarioResult
rows.

Same real-Postgres, real-transaction, real-business-logic-function
pattern as tests/test_simulation_adapter_e2e.py (which this file reuses
directly, per QUAN-15 Phase 2 approval: hand-constructed Assessment/
AssessmentRiskModelSelection rows matching QUAN-40's real auto-select-
all-8 behavior, then real calibrate_assessment()/submit_review() direct
function calls -- no HTTP/TestClient this phase, that's Phase 3's
concern).
"""
from __future__ import annotations

import uuid

import numpy as np
import pytest
from sqlalchemy import event
from sqlalchemy.orm import Session

from app import review_gate as rg
from app.assessment_models import Assessment, AssessmentRiskModelSelection
from app.calibration_engine import calibrate_assessment
from app.database import engine
from app.knowledge_models import KnowledgeBaseVersion, RiskModel
from app.models import Organisation, User
from app.simulation_models import SimulationRun, SimulationScenarioResult
from quantivis_core.simulation import run_simulation

from app import simulation_engine as se

REAL_KB_LABEL = "v1.0"


@pytest.fixture()
def db():
    """Same outer-transaction/savepoint pattern as
    test_simulation_adapter_e2e.py's `db` fixture -- see that file (or
    test_calibration_engine.py, the original) for the full rationale."""
    connection = engine.connect()
    outer_transaction = connection.begin()
    session = Session(bind=connection)

    nested = connection.begin_nested()

    @event.listens_for(session, "after_transaction_end")
    def _restart_savepoint(sess, trans):
        nonlocal nested
        if not nested.is_active:
            nested = connection.begin_nested()

    yield session

    session.close()
    outer_transaction.rollback()
    connection.close()


@pytest.fixture()
def org_and_user(db):
    org = Organisation(id=uuid.uuid4(), name="QUAN-15 simulation_engine test org")
    user = User(
        id=uuid.uuid4(),
        email=f"sim-engine-{uuid.uuid4()}@example.invalid",
        hashed_password="x",
        full_name="Simulation Engine Test User",
    )
    db.add(org)
    db.add(user)
    db.commit()
    return org, user


def _real_kb_version_id(db):
    return db.query(KnowledgeBaseVersion.id).filter(KnowledgeBaseVersion.label == REAL_KB_LABEL).scalar()


def _all_real_risk_model_ids(db, kb_id):
    return [
        row[0] for row in
        db.query(RiskModel.id).filter(RiskModel.knowledge_base_version_id == kb_id).order_by(RiskModel.sequence_number).all()
    ]


def _make_approved_assessment(db, org, user, kb_id, risk_model_ids):
    """Real assessment, all real risk models selected (QUAN-40's own
    auto-select-all behavior), calibrated and approved via the real
    business-logic functions -- matching test_simulation_adapter_e2e.py's
    already-approved bit-exact fixture exactly."""
    assessment = Assessment(
        id=uuid.uuid4(), organisation_id=org.id, knowledge_base_version_id=kb_id,
        status="draft", created_by=user.id,
    )
    db.add(assessment)
    for rm_id in risk_model_ids:
        db.add(AssessmentRiskModelSelection(id=uuid.uuid4(), assessment_id=assessment.id, risk_model_id=rm_id))
    db.commit()
    db.refresh(assessment)

    calibrate_assessment(db, assessment)
    assert assessment.status == "calibrated"

    rg.submit_review(db, assessment, reviewer=user, status="approved", notes=None)
    assert assessment.status == "approved"

    return assessment


def test_run_and_persist_creates_one_run_and_n_scenario_results(db, org_and_user):
    org, user = org_and_user
    kb_id = _real_kb_version_id(db)
    risk_model_ids = _all_real_risk_model_ids(db, kb_id)
    assessment = _make_approved_assessment(db, org, user, kb_id, risk_model_ids)

    simulation_run = se.run_and_persist_simulation(db, assessment.id)

    assert simulation_run.id is not None
    assert simulation_run.assessment_id == assessment.id
    assert simulation_run.status == "completed"
    assert simulation_run.trials == se.N_TRIALS
    assert simulation_run.seed == se.SEED
    assert simulation_run.correlated is True
    assert simulation_run.knowledge_base_version_id == kb_id

    persisted_run = db.get(SimulationRun, simulation_run.id)
    assert persisted_run is not None

    scenario_results = (
        db.query(SimulationScenarioResult)
        .filter(SimulationScenarioResult.simulation_run_id == simulation_run.id)
        .all()
    )
    assert len(scenario_results) == len(risk_model_ids) == 8
    assert {r.risk_model_id for r in scenario_results} == set(risk_model_ids)


def test_summary_statistics_match_direct_numpy_computation_on_same_arrays(db, org_and_user):
    """Verifies persisted stats against the SAME bit-exact-proven arrays
    Phase 1 already verified -- not a second, independently-trusted
    computation path (QUAN-15 Phase 2 test plan item 2 and item 7)."""
    org, user = org_and_user
    kb_id = _real_kb_version_id(db)
    risk_model_ids = _all_real_risk_model_ids(db, kb_id)
    assessment = _make_approved_assessment(db, org, user, kb_id, risk_model_ids)

    simulation_run = se.run_and_persist_simulation(db, assessment.id)

    # Recompute independently, directly from a fresh run_simulation() call
    # using the same adapter output + FX values run_and_persist_simulation
    # itself used -- this is Phase 1's own already-verified adapter, not a
    # new trust assumption.
    from app.simulation_adapter import load_simulation_inputs
    inputs = load_simulation_inputs(db, assessment.id)
    kb = db.get(KnowledgeBaseVersion, kb_id)
    result = run_simulation(
        inputs["scenarios"],
        float(kb.fx_min), float(kb.fx_ml), float(kb.fx_max), float(kb.base_fx),
        n_trials=se.N_TRIALS, seed=se.SEED,
        correlation_matrix=inputs["correlation_matrix"], cascade_rules=inputs["cascade_rules"],
    )

    assert float(simulation_run.eal_mean) == pytest.approx(float(np.mean(result.total_loss)))
    assert float(simulation_run.eal_median) == pytest.approx(float(np.median(result.total_loss)))
    assert float(simulation_run.p95) == pytest.approx(float(np.percentile(result.total_loss, 95)))
    assert float(simulation_run.p99) == pytest.approx(float(np.percentile(result.total_loss, 99)))

    risk_model_id_by_code = {
        rm_id: code for rm_id, code in
        db.query(RiskModel.id, RiskModel.code).filter(RiskModel.knowledge_base_version_id == kb_id).all()
    }
    code_by_risk_model_id = {v: k for k, v in risk_model_id_by_code.items()}

    scenario_results = (
        db.query(SimulationScenarioResult)
        .filter(SimulationScenarioResult.simulation_run_id == simulation_run.id)
        .all()
    )
    checked = 0
    for r in scenario_results:
        code = risk_model_id_by_code[r.risk_model_id]
        losses = result.per_scenario_losses[code]
        assert float(r.mean) == pytest.approx(float(np.mean(losses)))
        assert float(r.median) == pytest.approx(float(np.median(losses)))
        assert float(r.p95) == pytest.approx(float(np.percentile(losses, 95)))
        assert float(r.p99) == pytest.approx(float(np.percentile(losses, 99)))
        checked += 1
    assert checked == 8


def test_contribution_pct_sums_to_100_percent(db, org_and_user):
    """Proves the A.3 identity, not just 'a number got stored': since
    total_loss is the exact per-trial sum of every per_scenario_losses
    array (quantivis_core.simulation.run_simulation), and mean is linear
    over that same finite sample, contribution_pct values MUST sum to
    exactly 100% (within float tolerance) -- this is an identity, not an
    approximation."""
    org, user = org_and_user
    kb_id = _real_kb_version_id(db)
    risk_model_ids = _all_real_risk_model_ids(db, kb_id)
    assessment = _make_approved_assessment(db, org, user, kb_id, risk_model_ids)

    simulation_run = se.run_and_persist_simulation(db, assessment.id)

    scenario_results = (
        db.query(SimulationScenarioResult)
        .filter(SimulationScenarioResult.simulation_run_id == simulation_run.id)
        .all()
    )
    total_contribution = sum(float(r.contribution_pct) for r in scenario_results)
    assert total_contribution == pytest.approx(100.0, abs=1e-6)


def test_rerun_on_same_assessment_appends_second_run_first_untouched(db, org_and_user):
    org, user = org_and_user
    kb_id = _real_kb_version_id(db)
    risk_model_ids = _all_real_risk_model_ids(db, kb_id)
    assessment = _make_approved_assessment(db, org, user, kb_id, risk_model_ids)

    first_run = se.run_and_persist_simulation(db, assessment.id)
    first_eal_mean = float(first_run.eal_mean)
    first_scenario_result_ids = {
        r.id for r in
        db.query(SimulationScenarioResult).filter(SimulationScenarioResult.simulation_run_id == first_run.id).all()
    }

    second_run = se.run_and_persist_simulation(db, assessment.id)

    assert second_run.id != first_run.id

    # First run's row is completely untouched -- append, not overwrite.
    db.refresh(first_run)
    assert float(first_run.eal_mean) == pytest.approx(first_eal_mean)
    unchanged_scenario_result_ids = {
        r.id for r in
        db.query(SimulationScenarioResult).filter(SimulationScenarioResult.simulation_run_id == first_run.id).all()
    }
    assert unchanged_scenario_result_ids == first_scenario_result_ids

    assert (
        db.query(SimulationRun).filter(SimulationRun.assessment_id == assessment.id).count() == 2
    )


def test_non_approved_assessment_raises_and_writes_nothing(db, org_and_user):
    org, user = org_and_user
    kb_id = _real_kb_version_id(db)
    risk_model_ids = _all_real_risk_model_ids(db, kb_id)

    # Draft -- never calibrated or approved.
    assessment = Assessment(
        id=uuid.uuid4(), organisation_id=org.id, knowledge_base_version_id=kb_id,
        status="draft", created_by=user.id,
    )
    db.add(assessment)
    for rm_id in risk_model_ids:
        db.add(AssessmentRiskModelSelection(id=uuid.uuid4(), assessment_id=assessment.id, risk_model_id=rm_id))
    db.commit()

    with pytest.raises(se.AssessmentNotApprovedError, match="draft"):
        se.run_and_persist_simulation(db, assessment.id)

    assert db.query(SimulationRun).filter(SimulationRun.assessment_id == assessment.id).count() == 0


def test_nonexistent_assessment_raises_named_error(db, org_and_user):
    with pytest.raises(se.SimulationEngineError, match="does not exist"):
        se.run_and_persist_simulation(db, uuid.uuid4())


def test_mid_transaction_failure_rolls_back_everything(db, org_and_user, monkeypatch):
    """Same technique as test_calibration_engine.py's
    test_mid_transaction_failure_rolls_back_everything: inject a failure
    AFTER the SimulationRun row has already been flushed to real
    Postgres within the open transaction, confirm the whole transaction
    -- including that already-flushed row -- rolls back to zero rows.

    Patches se.SimulationScenarioResult itself (not np.median/np.mean --
    those resolve to the actual numpy module object, shared with
    quantivis_core.simulation's own internal np.median call inside
    run_simulation() itself, so patching them would trigger before any
    row is even built, a pre-write failure rather than a genuine
    mid-transaction one). The per-scenario loop only starts building
    SimulationScenarioResult rows after SimulationRun has already been
    added and flushed, so this is a clean, deterministic mid-transaction
    injection point.
    """
    org, user = org_and_user
    kb_id = _real_kb_version_id(db)
    risk_model_ids = _all_real_risk_model_ids(db, kb_id)
    assessment = _make_approved_assessment(db, org, user, kb_id, risk_model_ids)

    def _boom(*args, **kwargs):
        raise RuntimeError("injected mid-transaction failure for rollback test")

    monkeypatch.setattr(se, "SimulationScenarioResult", _boom)

    pre_results_count = db.query(SimulationScenarioResult).count()

    with pytest.raises(RuntimeError, match="injected mid-transaction failure"):
        se.run_and_persist_simulation(db, assessment.id)

    assert db.query(SimulationRun).filter(SimulationRun.assessment_id == assessment.id).count() == 0
    assert (
        db.query(SimulationScenarioResult)
        .filter(
            SimulationScenarioResult.simulation_run_id.in_(
                db.query(SimulationRun.id).filter(SimulationRun.assessment_id == assessment.id)
            )
        )
        .count()
        == 0
    )
    assert db.query(SimulationScenarioResult).count() == pre_results_count

