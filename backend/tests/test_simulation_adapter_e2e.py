"""
QUAN-15 Phase 1D: the actual proof that app.simulation_adapter is
correct -- not "the numbers look reasonable."

Builds one real assessment against the real seeded Knowledge Base v1.0
(all 8 real risk models, real cascade/correlation defaults), using the
REAL business-logic functions (calibrate_assessment, submit_review) --
not hand-inserted CalibratedScenario/CalibratedCascadeRule/
CalibratedCorrelation rows -- so this exercises the real calibration and
review-gate code paths, matching the real-Postgres, real-transaction
pattern test_calibration_engine.py/test_review_gate.py already
established (there is no HTTP /simulate endpoint yet to route through --
Phase 3, not this phase -- so calling the real functions directly,
in-process, against real Postgres, is the equivalent-strength proof for
a module with no route of its own).

No AssessmentControlResponse is ever submitted, so every applicable
control resolves to "not_implemented" (adjustment_value 1.00) --
residual_exposure_fraction stays 1.0 everywhere, meaning every
CalibratedScenario value is identical to the real seeded baseline. This
is deliberate: it makes the adapter's output directly comparable to
tests/fixtures/adapter_reference_v1 (generated straight from risk_models'
baseline values), isolating exactly what this phase needs to prove --
the adapter's Postgres -> quantivis_core mapping introduces no
transcription/ordering/lookup error -- without needing calibration
math to also match (that's calibration_engine.py's own, already-tested
concern).

See tests/fixtures/adapter_reference_v1/README.md for why this
reference is legitimately different from golden_master_v4, not a
second, possibly-stale copy of the same thing.
"""
from __future__ import annotations

import pathlib
import uuid

import numpy as np
import pytest
from sqlalchemy import event
from sqlalchemy.orm import Session

from app import review_gate as rg
from app.assessment_models import (
    Assessment,
    AssessmentRiskModelSelection,
    CalibratedCascadeRule,
    CalibratedScenario,
)
from app.calibration_engine import calibrate_assessment
from app.database import engine
from app.knowledge_models import KnowledgeBaseVersion, RiskModel
from app.models import Organisation, User
from app.simulation_adapter import (
    ScenarioReferenceNotInAssessmentError,
    load_baseline_simulation_inputs,
    load_simulation_inputs,
)
from quantivis_core.simulation import run_simulation

REAL_KB_LABEL = "v1.0"
N_TRIALS = 10_000
SEED = 42

FIXTURE_PATH = (
    pathlib.Path(__file__).resolve().parent
    / "fixtures" / "adapter_reference_v1" / "adapter_reference_v1_seed42_trials10000.npz"
)


@pytest.fixture()
def db():
    """Same outer-transaction/savepoint pattern as test_calibration_engine.py's
    `db` fixture -- see that file for the full rationale."""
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
    org = Organisation(id=uuid.uuid4(), name="QUAN-15 simulation_adapter e2e test org")
    user = User(
        id=uuid.uuid4(),
        email=f"sim-adapter-e2e-{uuid.uuid4()}@example.invalid",
        hashed_password="x",
        full_name="Simulation Adapter E2E Test User",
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


def test_adapter_output_matches_adapter_reference_v1_bit_exact(db, org_and_user):
    if not FIXTURE_PATH.exists():
        pytest.skip(f"adapter_reference_v1 fixture not found at {FIXTURE_PATH}")

    org, user = org_and_user
    kb_id = _real_kb_version_id(db)
    risk_model_ids = _all_real_risk_model_ids(db, kb_id)
    assert len(risk_model_ids) == 8, f"expected 8 real risk models, found {len(risk_model_ids)}"

    # Real assessment, all 8 real risk models selected -- matching
    # QUAN-40's own create-assessment behavior (auto-select every
    # applicable risk model), built directly here since there is no
    # HTTP endpoint boundary this backend-only test needs to cross.
    assessment = Assessment(
        id=uuid.uuid4(), organisation_id=org.id, knowledge_base_version_id=kb_id,
        status="draft", created_by=user.id,
    )
    db.add(assessment)
    for rm_id in risk_model_ids:
        db.add(AssessmentRiskModelSelection(id=uuid.uuid4(), assessment_id=assessment.id, risk_model_id=rm_id))
    db.commit()
    db.refresh(assessment)

    # Real calibration -- no AssessmentControlResponse submitted, so
    # every applicable control defaults to not_implemented and
    # residual_exposure_fraction is 1.0 everywhere: CalibratedScenario
    # values equal the real seeded baseline values exactly.
    calibrate_assessment(db, assessment)
    assert assessment.status == "calibrated"

    # Real review-gate approval -- required before a simulation would
    # ever be allowed to run once Phase 3's gate exists; exercised here
    # too so this fixture assessment matches the real lifecycle a
    # production simulation request would see.
    rg.submit_review(db, assessment, reviewer=user, status="approved", notes=None)
    assert assessment.status == "approved"

    # The adapter itself -- this is what this phase is actually proving.
    inputs = load_simulation_inputs(db, assessment.id)
    assert len(inputs["scenarios"]) == 8
    assert len(inputs["cascade_rules"]) == 4
    assert inputs["correlation_matrix"].shape == (8, 8)

    kb = db.get(KnowledgeBaseVersion, kb_id)
    result = run_simulation(
        inputs["scenarios"],
        float(kb.fx_min), float(kb.fx_ml), float(kb.fx_max), float(kb.base_fx),
        n_trials=N_TRIALS,
        seed=SEED,
        correlation_matrix=inputs["correlation_matrix"],
        cascade_rules=inputs["cascade_rules"],
    )
    assert result.correlation_matrix_repaired is False

    with np.load(FIXTURE_PATH) as fixture:
        np.testing.assert_array_equal(result.total_loss, fixture["total_loss"], err_msg="total_loss mismatch")
        np.testing.assert_array_equal(result.fx_draws, fixture["fx_draws"], err_msg="fx_draws mismatch")
        np.testing.assert_array_equal(
            result.events_by_scenario, fixture["events_by_scenario"], err_msg="events_by_scenario mismatch"
        )

        checked = 0
        for scenario in inputs["scenarios"]:
            loss_key = f"scenario_loss__{scenario.code}"
            secondary_key = f"scenario_secondary__{scenario.code}"
            assert loss_key in fixture.files, f"fixture missing {loss_key}"
            assert secondary_key in fixture.files, f"fixture missing {secondary_key}"

            np.testing.assert_array_equal(
                result.per_scenario_losses[scenario.code], fixture[loss_key],
                err_msg=f"scenario_loss mismatch for {scenario.code!r}",
            )
            np.testing.assert_array_equal(
                result.per_scenario_secondary[scenario.code], fixture[secondary_key],
                err_msg=f"scenario_secondary mismatch for {scenario.code!r}",
            )
            checked += 1

        assert checked == 8, f"expected to check 8 scenarios, checked {checked}"


def test_load_simulation_inputs_orders_by_sequence_number_not_insertion_order(db, org_and_user):
    """
    Deliberately proves the ORDER BY is load-bearing, not merely present
    in the code -- the exact distinction raised against this test suite:
    "the code contains order_by" and "a test proves order_by is
    load-bearing" are different claims. QUAN-30/31/34 were all masked by
    data that happened to look right by coincidence (insertion order
    matching the correct order); the real E2E test above builds its
    assessment via calibrate_assessment(), which itself queries
    RiskModel ordered by sequence_number, so insertion order and
    sequence_number order coincide there too -- it does NOT rule out a
    caller that forgot ORDER BY. This test rules it out directly: rows
    are inserted in a DELIBERATELY scrambled order relative to their
    sequence_number, bypassing calibrate_assessment entirely for full
    control over insertion order.
    """
    org, user = org_and_user
    kb_id = _real_kb_version_id(db)
    real_risk_model_ids = _all_real_risk_model_ids(db, kb_id)

    assessment = Assessment(
        id=uuid.uuid4(), organisation_id=org.id, knowledge_base_version_id=kb_id,
        status="draft", created_by=user.id,
    )
    db.add(assessment)
    db.commit()

    # Three CalibratedScenario rows, inserted with sequence_number
    # 30, 10, 20 -- IN THAT ORDER -- so insertion order is [30, 10, 20]
    # but the correct sequence_number order is [10, 20, 30]. Reusing
    # three distinct real risk_model_ids purely to satisfy the FK; their
    # own sequence_number is irrelevant here since CalibratedScenario
    # carries its own copy, set explicitly below.
    scenario_kwargs = dict(
        tef_min=1.0, tef_ml=2.0, tef_max=3.0, vulnerability=0.5,
        primary_loss_min=1000.0, primary_loss_ml=2000.0, primary_loss_max=3000.0,
        fx_share=0.1, secondary_probability=0.1,
        secondary_loss_min=10.0, secondary_loss_ml=20.0, secondary_loss_max=30.0,
        confidence="Medium",
    )
    scenario_seq_30 = CalibratedScenario(
        id=uuid.uuid4(), assessment_id=assessment.id, risk_model_id=real_risk_model_ids[0],
        sequence_number=30, **scenario_kwargs,
    )
    scenario_seq_10 = CalibratedScenario(
        id=uuid.uuid4(), assessment_id=assessment.id, risk_model_id=real_risk_model_ids[1],
        sequence_number=10, **scenario_kwargs,
    )
    scenario_seq_20 = CalibratedScenario(
        id=uuid.uuid4(), assessment_id=assessment.id, risk_model_id=real_risk_model_ids[2],
        sequence_number=20, **scenario_kwargs,
    )
    db.add(scenario_seq_30)
    db.commit()
    db.add(scenario_seq_10)
    db.commit()
    db.add(scenario_seq_20)
    db.commit()

    # Two CalibratedCascadeRule rows, inserted with sequence_number 5
    # then 1 -- insertion order [5, 1], correct order [1, 5].
    cascade_seq_5 = CalibratedCascadeRule(
        id=uuid.uuid4(), assessment_id=assessment.id,
        trigger_scenario_id=scenario_seq_30.id, affected_scenario_id=scenario_seq_10.id,
        uplift=0.4, sequence_number=5,
    )
    cascade_seq_1 = CalibratedCascadeRule(
        id=uuid.uuid4(), assessment_id=assessment.id,
        trigger_scenario_id=scenario_seq_10.id, affected_scenario_id=scenario_seq_20.id,
        uplift=0.2, sequence_number=1,
    )
    db.add(cascade_seq_5)
    db.commit()
    db.add(cascade_seq_1)
    db.commit()

    inputs = load_simulation_inputs(db, assessment.id)

    # If ORDER BY sequence_number were missing (e.g. relying on
    # insertion/primary-key order instead), this would come back
    # [30, 10, 20] -- the actual insertion order -- not [10, 20, 30].
    returned_sequence_numbers = [s.sequence_number for s in inputs["scenarios"]]
    assert returned_sequence_numbers == [10, 20, 30], (
        f"scenarios not ordered by sequence_number: got {returned_sequence_numbers}, "
        f"expected [10, 20, 30] -- insertion order was [30, 10, 20]"
    )

    returned_cascade_sequence_numbers = [c.sequence_number for c in inputs["cascade_rules"]]
    assert returned_cascade_sequence_numbers == [1, 5], (
        f"cascade_rules not ordered by sequence_number: got {returned_cascade_sequence_numbers}, "
        f"expected [1, 5] -- insertion order was [5, 1]"
    )


def test_load_simulation_inputs_raises_named_error_for_cascade_row_referencing_outside_scenario(db, org_and_user):
    """
    A CalibratedCascadeRule (or CalibratedCorrelation) row referencing a
    scenario_id outside the assessment's own CalibratedScenario rows is a
    genuine data-integrity anomaly, not a legitimate future partial-
    selection case -- found while directly answering whether the
    correlation matrix's "skip an unknown code" path was an intentional
    design choice for that case. It wasn't: this fails loudly with a
    named error instead, both because a bare KeyError on a UUID is a
    poor failure mode and because build_correlation_matrix's own silent
    skip is only meant as defence-in-depth for direct/synthetic use of
    that pure function, not something the real adapter path should ever
    rely on reaching.

    The "outside" scenario_id must be a REAL CalibratedScenario row --
    just one belonging to a DIFFERENT assessment -- not a fabricated
    uuid.uuid4(). calibrated_cascade_rules.affected_scenario_id carries a
    real Postgres FK to calibrated_scenarios.id, which only requires the
    referenced row to exist *somewhere* in that table, not that it
    belongs to the same assessment_id -- a fully-fabricated UUID fails at
    the INSERT itself (IntegrityError: ForeignKeyViolation), before ever
    reaching load_simulation_inputs(). That FK is therefore NOT redundant
    with ScenarioReferenceNotInAssessmentError: it catches "references a
    scenario that doesn't exist at all", while this test proves the
    adapter catches the DB constraint's blind spot -- "references a
    scenario that exists, but not in this assessment".
    """
    org, user = org_and_user
    kb_id = _real_kb_version_id(db)
    real_risk_model_ids = _all_real_risk_model_ids(db, kb_id)

    assessment = Assessment(
        id=uuid.uuid4(), organisation_id=org.id, knowledge_base_version_id=kb_id,
        status="draft", created_by=user.id,
    )
    other_assessment = Assessment(
        id=uuid.uuid4(), organisation_id=org.id, knowledge_base_version_id=kb_id,
        status="draft", created_by=user.id,
    )
    db.add(assessment)
    db.add(other_assessment)
    db.commit()

    scenario_kwargs = dict(
        tef_min=1.0, tef_ml=2.0, tef_max=3.0, vulnerability=0.5,
        primary_loss_min=1000.0, primary_loss_ml=2000.0, primary_loss_max=3000.0,
        fx_share=0.1, secondary_probability=0.1,
        secondary_loss_min=10.0, secondary_loss_ml=20.0, secondary_loss_max=30.0,
        confidence="Medium",
    )
    only_scenario = CalibratedScenario(
        id=uuid.uuid4(), assessment_id=assessment.id, risk_model_id=real_risk_model_ids[0],
        sequence_number=1, **scenario_kwargs,
    )
    # A real CalibratedScenario row, but belonging to other_assessment,
    # not assessment -- this satisfies the real FK (the row genuinely
    # exists in calibrated_scenarios) while still being genuinely outside
    # assessment's own scenario set.
    other_assessments_scenario = CalibratedScenario(
        id=uuid.uuid4(), assessment_id=other_assessment.id, risk_model_id=real_risk_model_ids[1],
        sequence_number=1, **scenario_kwargs,
    )
    db.add(only_scenario)
    db.add(other_assessments_scenario)
    db.commit()

    # A cascade row (scoped to `assessment`) whose affected_scenario_id
    # points at a scenario that is real, but belongs to other_assessment
    # -- the anomaly this guards against.
    bad_cascade = CalibratedCascadeRule(
        id=uuid.uuid4(), assessment_id=assessment.id,
        trigger_scenario_id=only_scenario.id, affected_scenario_id=other_assessments_scenario.id,
        uplift=0.3, sequence_number=1,
    )
    db.add(bad_cascade)
    db.commit()

    with pytest.raises(ScenarioReferenceNotInAssessmentError, match="CalibratedCascadeRule"):
        load_simulation_inputs(db, assessment.id)


def test_baseline_simulation_inputs_matches_adapter_reference_v1_bit_exact(db):
    """QUAN-53: proves that load_baseline_simulation_inputs() directly produces
    the exact bit-for-bit outputs matching adapter_reference_v1 fixture (which
    was hand-generated from the real Reference Model v1 baseline tables)."""
    if not FIXTURE_PATH.exists():
        pytest.skip(f"adapter_reference_v1 fixture not found at {FIXTURE_PATH}")

    kb = db.query(KnowledgeBaseVersion).filter(KnowledgeBaseVersion.label == REAL_KB_LABEL).one()
    baseline_inputs = load_baseline_simulation_inputs(db, kb.id)

    assert len(baseline_inputs["scenarios"]) == 8
    # Scenarios must be in strict sequence_number order
    assert [s.sequence_number for s in baseline_inputs["scenarios"]] == list(range(1, 9))

    result = run_simulation(
        baseline_inputs["scenarios"],
        float(kb.fx_min), float(kb.fx_ml), float(kb.fx_max), float(kb.base_fx),
        n_trials=N_TRIALS,
        seed=SEED,
        correlation_matrix=baseline_inputs["correlation_matrix"],
        cascade_rules=baseline_inputs["cascade_rules"],
    )

    ref = np.load(FIXTURE_PATH)
    np.testing.assert_array_equal(result.total_loss, ref["total_loss"])
    np.testing.assert_array_equal(result.fx_draws, ref["fx_draws"])
    np.testing.assert_array_equal(result.events_by_scenario, ref["events_by_scenario"])

    for s in baseline_inputs["scenarios"]:
        np.testing.assert_array_equal(
            result.per_scenario_losses[s.code],
            ref[f"scenario_loss__{s.code}"],
        )
        np.testing.assert_array_equal(
            result.per_scenario_secondary[s.code],
            ref[f"scenario_secondary__{s.code}"],
        )

