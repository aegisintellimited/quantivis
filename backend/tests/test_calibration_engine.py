"""
Tests for app.calibration_engine (QUAN-13 Phase 4c).

Deliberately run against the REAL Postgres instance (via app.database's
engine, DATABASE_URL as configured for the running stack), NOT the
in-memory SQLite pattern test_auth.py uses. This is a direct application
of CLAUDE.md's verification standard: this suite exercises real
multi-table FK behaviour and real transaction rollback semantics, both
of which are exactly the class of thing that was already proven to
behave differently (or not exist at all) on SQLite during this project
(the Postgres ENUM double-create and enum name-vs-value bugs). Rollback
correctness in particular cannot be verified against SQLite's simpler
transaction model with the same confidence.

Every test's `db` session is joined to one outer transaction that is
ALWAYS rolled back at teardown (see the `db` fixture's own docstring) --
this real Postgres instance is the one shared, always-on dev database
(see CLAUDE.md's "one checkout" note), and nothing any test does here
can reach its real tables.

Two kinds of fixtures are used:
- `synthetic_kb`: an isolated, throwaway KnowledgeBaseVersion + RiskModels
  + FairMappingRules + FairMappingRuleApplicability, fully independent
  of the real seeded v1.0 Knowledge Base, giving full control over edge
  cases (zero applicable controls, exactly one applicable control,
  forced rollback scenarios) without ever touching real seeded data.
- Real KB v1.0 data (ransomware, bec_payment_fraud, the actual 40
  fair_mapping_rules + 176 applicability rows) for the hand-computed and
  real-collision tests, to prove the engine works against what's
  actually seeded, not just synthetic fixtures.

Every test also creates its own throwaway Organisation/User/Assessment
and cleans them up in a `finally` block -- this is now defense in depth
on top of the outer-transaction rollback above, not the sole safety net
it used to be (a real incident during this suite's development showed
manual teardown alone isn't durable -- see the `db` fixture's docstring).
"""
from __future__ import annotations

import uuid

import pytest
from sqlalchemy import event
from sqlalchemy.orm import Session

from app import calibration_engine as ce
from app.assessment_models import (
    Assessment,
    AssessmentControlResponse,
    AssessmentRiskModelSelection,
    CalibratedCascadeRule,
    CalibratedCorrelation,
    CalibratedScenario,
    CalibrationAppliedRule,
)
from app.database import engine
from app.knowledge_models import (
    CascadeRuleDefault,
    CorrelationDefault,
    FairMappingRule,
    FairMappingRuleApplicability,
    KnowledgeBaseVersion,
    RiskModel,
)
from app.models import Organisation, User

REAL_KB_LABEL = "v1.0"


# --- fixtures -----------------------------------------------------------

@pytest.fixture()
def db():
    """
    Every test's session is joined to one outer transaction + a
    SAVEPOINT-restart listener (the standard SQLAlchemy "join a Session
    into an external transaction" pattern), and the outer transaction is
    ALWAYS rolled back at teardown -- regardless of whether the test
    passed, failed, or errored, and regardless of how many times
    calibration_engine.py itself calls db.commit() internally (each such
    commit only closes the current SAVEPOINT, which the listener
    immediately reopens; the outer transaction is never committed here).

    This replaces relying on each fixture's own manual DELETE-based
    teardown to reliably run and succeed. That approach broke the first
    time a fixture's setup failed mid-commit (a real incident during this
    suite's own development): Postgres aborted the shared session's
    transaction, and every other fixture sharing that session then failed
    ITS teardown too (PendingRollbackError), leaving 19 orphaned test
    rows that had to be found and cleaned up by hand. Under this pattern
    that failure mode is structurally impossible -- nothing any test does
    can ever reach the real tables unless this fixture's teardown
    explicitly commits, which it never does.
    """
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
    org = Organisation(id=uuid.uuid4(), name="QUAN-13 calibration_engine test org")
    user = User(
        id=uuid.uuid4(),
        email=f"calib-test-{uuid.uuid4()}@example.invalid",
        hashed_password="x",
        full_name="Calibration Test User",
    )
    db.add(org)
    db.add(user)
    db.commit()
    yield org, user
    db.delete(user)
    db.delete(org)
    db.commit()


@pytest.fixture()
def synthetic_kb(db):
    kb_version = KnowledgeBaseVersion(id=uuid.uuid4(), label=f"tst-{uuid.uuid4().hex[:8]}", is_current=False)
    db.add(kb_version)
    db.commit()

    state = {"kb_version": kb_version, "risk_models": {}, "rules": {}}

    def add_risk_model(code, name, sequence_number, **baseline_overrides):
        baseline = dict(
            baseline_tef_min=1.0, baseline_tef_ml=2.0, baseline_tef_max=3.0,
            baseline_vulnerability=0.5,
            baseline_primary_loss_min=1000.0, baseline_primary_loss_ml=2000.0, baseline_primary_loss_max=3000.0,
            baseline_fx_share=0.0, baseline_secondary_probability=0.0,
            baseline_secondary_loss_min=0.0, baseline_secondary_loss_ml=0.0, baseline_secondary_loss_max=0.0,
            baseline_confidence="Medium",
        )
        baseline.update(baseline_overrides)
        rm = RiskModel(
            id=uuid.uuid4(), knowledge_base_version_id=kb_version.id,
            code=code, name=name, sequence_number=sequence_number, **baseline,
        )
        db.add(rm)
        state["risk_models"][code] = rm
        return rm

    def add_rule(control_code, maturity_level, target_parameter, adjustment_value, applicable_risk_model_codes):
        rule = FairMappingRule(
            id=uuid.uuid4(), knowledge_base_version_id=kb_version.id,
            control_code=control_code, maturity_level=maturity_level,
            target_parameter=target_parameter, adjustment_type="multiplier",
            adjustment_value=adjustment_value, rationale="synthetic test rule",
            source_citation="synthetic test citation", basis="modelling_judgment",
            tier_description="synthetic test tier description",
        )
        db.add(rule)
        db.flush()
        state["rules"][(control_code, maturity_level)] = rule
        for rm_code in applicable_risk_model_codes:
            db.add(FairMappingRuleApplicability(
                id=uuid.uuid4(), fair_mapping_rule_id=rule.id, risk_model_id=state["risk_models"][rm_code].id,
            ))
        return rule

    state["add_risk_model"] = add_risk_model
    state["add_rule"] = add_rule
    yield state

    kb_id = kb_version.id
    rule_ids = [r.id for r in state["rules"].values()]
    rm_ids = [rm.id for rm in state["risk_models"].values()]
    if rule_ids:
        db.query(FairMappingRuleApplicability).filter(
            FairMappingRuleApplicability.fair_mapping_rule_id.in_(rule_ids)
        ).delete(synchronize_session=False)
        db.query(FairMappingRule).filter(FairMappingRule.id.in_(rule_ids)).delete(synchronize_session=False)
    db.query(CascadeRuleDefault).filter(CascadeRuleDefault.knowledge_base_version_id == kb_id).delete(
        synchronize_session=False
    )
    db.query(CorrelationDefault).filter(CorrelationDefault.knowledge_base_version_id == kb_id).delete(
        synchronize_session=False
    )
    if rm_ids:
        db.query(RiskModel).filter(RiskModel.id.in_(rm_ids)).delete(synchronize_session=False)
    db.query(KnowledgeBaseVersion).filter(KnowledgeBaseVersion.id == kb_id).delete(synchronize_session=False)
    db.commit()


def _make_assessment(db, org, user, kb_version_id, risk_model_ids, control_responses=None):
    assessment = Assessment(
        id=uuid.uuid4(), organisation_id=org.id, knowledge_base_version_id=kb_version_id,
        status="draft", created_by=user.id,
    )
    db.add(assessment)
    for rm_id in risk_model_ids:
        db.add(AssessmentRiskModelSelection(id=uuid.uuid4(), assessment_id=assessment.id, risk_model_id=rm_id))
    for control_code, maturity_level in (control_responses or {}).items():
        db.add(AssessmentControlResponse(
            id=uuid.uuid4(), assessment_id=assessment.id, control_code=control_code, maturity_level=maturity_level
        ))
    db.commit()
    db.refresh(assessment)
    return assessment


def _cleanup_assessment(db, assessment_id):
    db.query(CalibrationAppliedRule).filter(CalibrationAppliedRule.assessment_id == assessment_id).delete(
        synchronize_session=False
    )
    db.query(CalibratedCascadeRule).filter(CalibratedCascadeRule.assessment_id == assessment_id).delete(
        synchronize_session=False
    )
    db.query(CalibratedCorrelation).filter(CalibratedCorrelation.assessment_id == assessment_id).delete(
        synchronize_session=False
    )
    db.query(CalibratedScenario).filter(CalibratedScenario.assessment_id == assessment_id).delete(
        synchronize_session=False
    )
    db.query(AssessmentControlResponse).filter(AssessmentControlResponse.assessment_id == assessment_id).delete(
        synchronize_session=False
    )
    db.query(AssessmentRiskModelSelection).filter(AssessmentRiskModelSelection.assessment_id == assessment_id).delete(
        synchronize_session=False
    )
    db.query(Assessment).filter(Assessment.id == assessment_id).delete(synchronize_session=False)
    db.commit()


def _real_kb_version_id(db):
    return db.query(KnowledgeBaseVersion.id).filter(KnowledgeBaseVersion.label == REAL_KB_LABEL).scalar()


def _real_risk_model_id(db, code):
    return db.query(RiskModel.id).filter(RiskModel.code == code).scalar()


# --- no applicable controls ---------------------------------------------

def test_no_applicable_controls_fraction_stays_one(db, org_and_user, synthetic_kb):
    org, user = org_and_user
    rm = synthetic_kb["add_risk_model"]("synthetic_isolated", "Synthetic Isolated Scenario", 1)
    db.commit()
    assessment = _make_assessment(db, org, user, synthetic_kb["kb_version"].id, [rm.id])
    try:
        ce.calibrate_assessment(db, assessment)
        db.refresh(assessment)
        assert assessment.status == "calibrated"
        scenario = db.query(CalibratedScenario).filter_by(assessment_id=assessment.id).one()
        assert float(scenario.vulnerability) == pytest.approx(rm.baseline_vulnerability)
        assert float(scenario.tef_ml) == pytest.approx(rm.baseline_tef_ml)
        assert float(scenario.primary_loss_ml) == pytest.approx(rm.baseline_primary_loss_ml)
        assert db.query(CalibrationAppliedRule).filter_by(assessment_id=assessment.id).count() == 0
    finally:
        _cleanup_assessment(db, assessment.id)


# --- one applicable control ----------------------------------------------

def test_one_applicable_control(db, org_and_user, synthetic_kb):
    org, user = org_and_user
    rm = synthetic_kb["add_risk_model"]("synthetic_one_control", "Synthetic One-Control Scenario", 1,
                                         baseline_vulnerability=0.4)
    for level, value in (("not_implemented", 1.0), ("basic", 0.5), ("intermediate", 0.3), ("advanced", 0.1)):
        synthetic_kb["add_rule"]("synthetic_control_a", level, "vulnerability", value, ["synthetic_one_control"])
    db.commit()

    assessment = _make_assessment(db, org, user, synthetic_kb["kb_version"].id, [rm.id],
                                   control_responses={"synthetic_control_a": "basic"})
    try:
        ce.calibrate_assessment(db, assessment)
        scenario = db.query(CalibratedScenario).filter_by(assessment_id=assessment.id).one()
        assert float(scenario.vulnerability) == pytest.approx(0.4 * 0.5)
        applied = db.query(CalibrationAppliedRule).filter_by(assessment_id=assessment.id).all()
        assert len(applied) == 1
        assert applied[0].answer_source == "explicit"
    finally:
        _cleanup_assessment(db, assessment.id)


# --- explicit not_implemented vs. genuinely missing response -------------

def test_explicit_not_implemented_vs_defaulted_same_value_different_source(db, org_and_user, synthetic_kb):
    org, user = org_and_user
    rm = synthetic_kb["add_risk_model"]("synthetic_answer_source", "Synthetic Answer-Source Scenario", 1)
    for level, value in (("not_implemented", 1.0), ("basic", 0.6), ("intermediate", 0.4), ("advanced", 0.2)):
        synthetic_kb["add_rule"]("synthetic_control_b", level, "vulnerability", value, ["synthetic_answer_source"])
    db.commit()

    assessment_explicit = _make_assessment(db, org, user, synthetic_kb["kb_version"].id, [rm.id],
                                            control_responses={"synthetic_control_b": "not_implemented"})
    assessment_missing = _make_assessment(db, org, user, synthetic_kb["kb_version"].id, [rm.id])
    try:
        ce.calibrate_assessment(db, assessment_explicit)
        ce.calibrate_assessment(db, assessment_missing)

        scenario_explicit = db.query(CalibratedScenario).filter_by(assessment_id=assessment_explicit.id).one()
        scenario_missing = db.query(CalibratedScenario).filter_by(assessment_id=assessment_missing.id).one()
        assert float(scenario_explicit.vulnerability) == pytest.approx(scenario_missing.vulnerability)

        applied_explicit = db.query(CalibrationAppliedRule).filter_by(assessment_id=assessment_explicit.id).one()
        applied_missing = db.query(CalibrationAppliedRule).filter_by(assessment_id=assessment_missing.id).one()
        assert applied_explicit.answer_source == "explicit"
        assert applied_missing.answer_source == "defaulted_unanswered"
    finally:
        _cleanup_assessment(db, assessment_explicit.id)
        _cleanup_assessment(db, assessment_missing.id)


# --- invalid maturity level ------------------------------------------------

def test_invalid_maturity_level_raises_and_writes_nothing(db, org_and_user, synthetic_kb):
    org, user = org_and_user
    rm = synthetic_kb["add_risk_model"]("synthetic_bad_maturity", "Synthetic Bad Maturity Scenario", 1)
    synthetic_kb["add_rule"]("synthetic_control_d", "not_implemented", "vulnerability", 1.0, ["synthetic_bad_maturity"])
    db.commit()
    assessment = _make_assessment(db, org, user, synthetic_kb["kb_version"].id, [rm.id],
                                   control_responses={"synthetic_control_d": "expert"})
    try:
        with pytest.raises(ce.InvalidMaturityLevelError):
            ce.calibrate_assessment(db, assessment)
        db.refresh(assessment)
        assert assessment.status == "draft"
        assert db.query(CalibratedScenario).filter_by(assessment_id=assessment.id).count() == 0
    finally:
        _cleanup_assessment(db, assessment.id)


# --- missing baseline -------------------------------------------------------

def test_missing_baseline_raises_and_writes_nothing(db, org_and_user, synthetic_kb):
    org, user = org_and_user
    rm = synthetic_kb["add_risk_model"]("synthetic_missing_baseline", "Synthetic Missing-Baseline Scenario", 1,
                                         baseline_vulnerability=None)
    db.commit()
    assessment = _make_assessment(db, org, user, synthetic_kb["kb_version"].id, [rm.id])
    try:
        with pytest.raises(ce.MissingBaselineError):
            ce.calibrate_assessment(db, assessment)
        db.refresh(assessment)
        assert assessment.status == "draft"
        assert db.query(CalibratedScenario).filter_by(assessment_id=assessment.id).count() == 0
        assert db.query(CalibrationAppliedRule).filter_by(assessment_id=assessment.id).count() == 0
    finally:
        _cleanup_assessment(db, assessment.id)


# --- cascade / correlation copy correctness ---------------------------------

def test_cascade_and_correlation_copy_correctness(db, org_and_user, synthetic_kb):
    org, user = org_and_user
    rm_a = synthetic_kb["add_risk_model"]("synthetic_trigger", "Synthetic Trigger Scenario", 1)
    rm_b = synthetic_kb["add_risk_model"]("synthetic_affected", "Synthetic Affected Scenario", 2)
    db.commit()

    db.add(CascadeRuleDefault(
        id=uuid.uuid4(), knowledge_base_version_id=synthetic_kb["kb_version"].id,
        trigger_risk_model_id=rm_a.id, affected_risk_model_id=rm_b.id,
        default_uplift_min=0.3, default_uplift_max=0.3, sequence_number=7,
    ))
    db.add(CorrelationDefault(
        id=uuid.uuid4(), knowledge_base_version_id=synthetic_kb["kb_version"].id,
        risk_model_a_id=rm_a.id, risk_model_b_id=rm_b.id,
        default_coefficient_min=0.2, default_coefficient_max=0.2,
    ))
    db.commit()

    assessment = _make_assessment(db, org, user, synthetic_kb["kb_version"].id, [rm_a.id, rm_b.id])
    try:
        ce.calibrate_assessment(db, assessment)

        scenario_a = db.query(CalibratedScenario).filter_by(assessment_id=assessment.id, risk_model_id=rm_a.id).one()
        scenario_b = db.query(CalibratedScenario).filter_by(assessment_id=assessment.id, risk_model_id=rm_b.id).one()
        assert scenario_a.sequence_number == 1
        assert scenario_b.sequence_number == 2

        cc = db.query(CalibratedCascadeRule).filter_by(assessment_id=assessment.id).one()
        assert cc.trigger_scenario_id == scenario_a.id
        assert cc.affected_scenario_id == scenario_b.id
        assert float(cc.uplift) == pytest.approx(0.3)
        assert cc.sequence_number == 7

        corr = db.query(CalibratedCorrelation).filter_by(assessment_id=assessment.id).one()
        assert corr.scenario_a_id == scenario_a.id
        assert corr.scenario_b_id == scenario_b.id
        assert float(corr.coefficient) == pytest.approx(0.2)
    finally:
        _cleanup_assessment(db, assessment.id)


# --- non-draft assessment left completely untouched -------------------------

def test_non_draft_assessment_left_completely_untouched(db, org_and_user, synthetic_kb):
    org, user = org_and_user
    rm = synthetic_kb["add_risk_model"]("synthetic_nondraft", "Synthetic Non-Draft Guard Scenario", 1)
    db.commit()
    assessment = _make_assessment(db, org, user, synthetic_kb["kb_version"].id, [rm.id])
    try:
        ce.calibrate_assessment(db, assessment)
        scenario_before = db.query(CalibratedScenario).filter_by(assessment_id=assessment.id).one()
        scenario_id_before = scenario_before.id
        vulnerability_before = scenario_before.vulnerability

        with pytest.raises(ce.AssessmentNotDraftError):
            ce.calibrate_assessment(db, assessment)

        db.refresh(assessment)
        assert assessment.status == "calibrated"
        scenarios_after = db.query(CalibratedScenario).filter_by(assessment_id=assessment.id).all()
        assert len(scenarios_after) == 1
        assert scenarios_after[0].id == scenario_id_before
        assert float(scenarios_after[0].vulnerability) == pytest.approx(vulnerability_before)
    finally:
        _cleanup_assessment(db, assessment.id)


# --- recalibration: delete-and-replace, not append; reproducibility --------

def test_recalibration_replaces_not_appends_and_is_reproducible(db, org_and_user, synthetic_kb):
    org, user = org_and_user
    rm = synthetic_kb["add_risk_model"]("synthetic_recal", "Synthetic Recalibration Scenario", 1)
    for level, value in (("not_implemented", 1.0), ("basic", 0.7), ("intermediate", 0.4), ("advanced", 0.1)):
        synthetic_kb["add_rule"]("synthetic_control_c", level, "vulnerability", value, ["synthetic_recal"])
    db.commit()

    assessment = _make_assessment(db, org, user, synthetic_kb["kb_version"].id, [rm.id],
                                   control_responses={"synthetic_control_c": "basic"})
    try:
        ce.calibrate_assessment(db, assessment)
        first_scenario = db.query(CalibratedScenario).filter_by(assessment_id=assessment.id).one()
        first_scenario_id = first_scenario.id
        first_applied_id = db.query(CalibrationAppliedRule).filter_by(assessment_id=assessment.id).one().id

        # change the answer, reset to draft (simulating the pre-Review-Gate correction flow), recalibrate
        assessment.status = "draft"
        response = db.query(AssessmentControlResponse).filter_by(
            assessment_id=assessment.id, control_code="synthetic_control_c"
        ).one()
        response.maturity_level = "advanced"
        db.commit()

        ce.calibrate_assessment(db, assessment)
        db.refresh(assessment)
        assert assessment.status == "calibrated"

        new_scenarios = db.query(CalibratedScenario).filter_by(assessment_id=assessment.id).all()
        assert len(new_scenarios) == 1  # replaced, not appended
        new_scenario = new_scenarios[0]
        new_scenario_id = new_scenario.id
        new_scenario_vulnerability = float(new_scenario.vulnerability)
        assert new_scenario_id != first_scenario_id  # genuinely a new row, not an in-place update
        assert new_scenario_vulnerability == pytest.approx(0.5 * 0.1)

        new_applied = db.query(CalibrationAppliedRule).filter_by(assessment_id=assessment.id).all()
        assert len(new_applied) == 1
        assert new_applied[0].id != first_applied_id

        # old rows genuinely gone -- proves delete-then-insert, not update-in-place
        assert db.query(CalibratedScenario).filter_by(id=first_scenario_id).count() == 0
        assert db.query(CalibrationAppliedRule).filter_by(id=first_applied_id).count() == 0

        # reproducibility: recalibrate again with the SAME answer, expect identical numeric output.
        # (new_scenario's own row is about to be deleted-and-replaced by this second recalibration,
        # so its value was captured above as a plain float before triggering it.)
        assessment.status = "draft"
        db.commit()
        ce.calibrate_assessment(db, assessment)
        reproduced_scenario = db.query(CalibratedScenario).filter_by(assessment_id=assessment.id).one()
        assert float(reproduced_scenario.vulnerability) == pytest.approx(new_scenario_vulnerability)
    finally:
        _cleanup_assessment(db, assessment.id)


# --- mid-transaction failure rolls back everything --------------------------

def test_mid_transaction_failure_rolls_back_everything(db, org_and_user, synthetic_kb, monkeypatch):
    org, user = org_and_user
    rm_a = synthetic_kb["add_risk_model"]("synthetic_rollback_a", "Synthetic Rollback Scenario A", 1)
    rm_b = synthetic_kb["add_risk_model"]("synthetic_rollback_b", "Synthetic Rollback Scenario B", 2)
    db.commit()

    db.add(CascadeRuleDefault(
        id=uuid.uuid4(), knowledge_base_version_id=synthetic_kb["kb_version"].id,
        trigger_risk_model_id=rm_a.id, affected_risk_model_id=rm_b.id,
        default_uplift_min=0.2, default_uplift_max=0.2, sequence_number=1,
    ))
    db.commit()

    assessment = _make_assessment(db, org, user, synthetic_kb["kb_version"].id, [rm_a.id, rm_b.id])

    def _boom(*args, **kwargs):
        raise RuntimeError("injected mid-transaction failure for rollback test")

    # By the time _write_calibrated_correlations runs, calibrated_scenarios and
    # calibrated_cascade_rules have already been flushed to real Postgres
    # within the open transaction (see calibration_engine.calibrate_assessment) --
    # this is a genuine mid-transaction failure, not a pre-write validation one.
    monkeypatch.setattr(ce, "_write_calibrated_correlations", _boom)

    try:
        with pytest.raises(RuntimeError, match="injected mid-transaction failure"):
            ce.calibrate_assessment(db, assessment)

        db.refresh(assessment)
        assert assessment.status == "draft"
        assert db.query(CalibratedScenario).filter_by(assessment_id=assessment.id).count() == 0
        assert db.query(CalibratedCascadeRule).filter_by(assessment_id=assessment.id).count() == 0
        assert db.query(CalibrationAppliedRule).filter_by(assessment_id=assessment.id).count() == 0

        # NOTE: a cross-session check via a separate SessionLocal() previously
        # lived here to prove the rollback was real at the Postgres level, not
        # just this session's in-memory view. Under the `db` fixture's
        # outer-transaction-always-rolled-back pattern (see the fixture's
        # docstring), that check no longer means what it used to: a genuinely
        # separate connection can't see ANY row from this test -- including
        # the Assessment itself -- regardless of whether calibration succeeded
        # or failed, since nothing this fixture does is ever actually
        # committed to the real tables. Confirmed directly: with the check
        # still in place, it failed with NoResultFound looking up the
        # Assessment row, not because rollback was wrong, but because the row
        # was never visible outside this session's transaction in the first
        # place. The in-session assertions above remain the correct, fully
        # meaningful proof here: calibration_engine.py's own db.rollback()
        # (inside its except block) is what removes the already-flushed rows
        # from THIS session's view -- without it, these same queries on this
        # same session would still see them, since flush already sent them to
        # Postgres within the open transaction.
    finally:
        _cleanup_assessment(db, assessment.id)


# --- hand-computed exact value: real 5-control ransomware/primary_loss_ml collision ---

def test_hand_computed_ransomware_five_control_collision(db, org_and_user):
    org, user = org_and_user
    kb_id = _real_kb_version_id(db)
    ransomware_id = _real_risk_model_id(db, "ransomware")
    assert kb_id is not None and ransomware_id is not None

    assessment = _make_assessment(
        db, org, user, kb_id, [ransomware_id],
        control_responses={
            "offline_immutable_backups": "advanced",
            "edr": "advanced",
            "siem": "advanced",
            "mdr": "advanced",
            "incident_response_plan": "advanced",
        },
    )
    try:
        ce.calibrate_assessment(db, assessment)
        db.refresh(assessment)
        assert assessment.status == "calibrated"

        scenario = db.query(CalibratedScenario).filter_by(assessment_id=assessment.id).one()

        expected_fraction = 0.25 * 0.45 * 0.55 * 0.35 * 0.5  # backups, edr, siem, mdr, irp all Advanced
        assert float(expected_fraction) == pytest.approx(0.010828125)

        # vulnerability/tef untouched: mfa/sat/pam (vulnerability) and
        # secure_email_gateway (tef) all left unanswered -> not_implemented -> 1.0
        assert float(scenario.vulnerability) == pytest.approx(0.1)
        assert float(scenario.tef_min) == pytest.approx(0.0)
        assert float(scenario.tef_ml) == pytest.approx(0.5)
        assert float(scenario.tef_max) == pytest.approx(5.0)

        assert float(scenario.primary_loss_min) == pytest.approx(100_000_000 * expected_fraction)
        assert float(scenario.primary_loss_ml) == pytest.approx(300_000_000 * expected_fraction)
        assert float(scenario.primary_loss_max) == pytest.approx(1_000_000_000 * expected_fraction)

        assert float(scenario.fx_share) == pytest.approx(0.0)
        assert float(scenario.secondary_probability) == pytest.approx(0.1)
        assert float(scenario.secondary_loss_min) == pytest.approx(0.0)
        assert float(scenario.secondary_loss_ml) == pytest.approx(77_000_000_000)
        assert float(scenario.secondary_loss_max) == pytest.approx(182_000_000_000)
        assert scenario.confidence == "Medium"

        applied = db.query(CalibrationAppliedRule).filter_by(assessment_id=assessment.id).all()
        assert len(applied) == 9  # all 9 applicable controls for ransomware, incl. the 4 defaulted ones

        applied_with_rule = (
            db.query(CalibrationAppliedRule, FairMappingRule)
            .join(FairMappingRule, FairMappingRule.id == CalibrationAppliedRule.fair_mapping_rule_id)
            .filter(CalibrationAppliedRule.assessment_id == assessment.id)
            .all()
        )
        by_parameter = {}
        for _, rule in applied_with_rule:
            by_parameter.setdefault(rule.target_parameter, set()).add(rule.control_code)

        assert by_parameter["primary_loss_ml"] == {
            "offline_immutable_backups", "edr", "siem", "mdr", "incident_response_plan",
        }
        assert by_parameter["vulnerability"] == {"mfa", "security_awareness_training", "pam"}
        assert by_parameter["tef"] == {"secure_email_gateway"}
    finally:
        _cleanup_assessment(db, assessment.id)


# --- controls on different parameters (real KB, bec_payment_fraud) ---------

def test_controls_on_different_parameters_real_kb(db, org_and_user):
    org, user = org_and_user
    kb_id = _real_kb_version_id(db)
    bec_id = _real_risk_model_id(db, "bec_payment_fraud")
    assert kb_id is not None and bec_id is not None

    assessment = _make_assessment(
        db, org, user, kb_id, [bec_id],
        control_responses={
            "mfa": "basic",  # vulnerability: 0.25
            "secure_email_gateway": "intermediate",  # tef: 0.15
            "edr": "basic",  # primary_loss_ml: 0.85
            # security_awareness_training, siem, mdr, incident_response_plan left unanswered -> 1.0 each
        },
    )
    try:
        ce.calibrate_assessment(db, assessment)
        scenario = db.query(CalibratedScenario).filter_by(assessment_id=assessment.id).one()

        assert float(scenario.vulnerability) == pytest.approx(0.2 * 0.25)
        assert float(scenario.tef_min) == pytest.approx(5 * 0.15)
        assert float(scenario.tef_ml) == pytest.approx(50 * 0.15)
        assert float(scenario.tef_max) == pytest.approx(500 * 0.15)
        assert float(scenario.primary_loss_min) == pytest.approx(500_000_000 * 0.85)
        assert float(scenario.primary_loss_ml) == pytest.approx(2_000_000_000 * 0.85)
        assert float(scenario.primary_loss_max) == pytest.approx(6_000_000_000 * 0.85)

        applied = db.query(CalibrationAppliedRule).filter_by(assessment_id=assessment.id).all()
        assert len(applied) == 7  # mfa, sat, edr, siem, mdr, seg, irp -- all applicable controls for bec
    finally:
        _cleanup_assessment(db, assessment.id)


# --- pinned-KB-version reproducibility: unaffected by a LATER KB update ----

def test_pinned_kb_version_unaffected_by_later_kb_update(db, org_and_user, synthetic_kb):
    """
    Proves ADR-011 pinning, not just "reran with the same input twice."

    Builds KB version A with a rule (synthetic_control_e/basic -> 0.5),
    calibrates an assessment pinned to A, THEN creates a second, wholly
    independent KB version B that reuses the SAME control_code + maturity_
    level with a DIFFERENT adjustment_value (0.9) -- exactly what a real
    Knowledge Base revision looks like, since control/risk-model codes are
    stable identifiers reused across versions by design. Confirms the
    already-pinned assessment's calibration still resolves against version
    A's rule, never B's, even though B now exists and shares the same
    (control_code, maturity_level) key.

    This test would have failed before the knowledge_base_version_id
    scoping fix in _resolve_control_maturity/_load_fair_mapping_rule_lookup
    -- both queried FairMappingRule globally, unscoped by KB version, so a
    second version reusing the same (control_code, maturity_level) pair
    could silently win the dict-comprehension key collision.
    """
    org, user = org_and_user
    rm_a = synthetic_kb["add_risk_model"]("synthetic_pin", "Synthetic Pinned Scenario", 1)
    synthetic_kb["add_rule"]("synthetic_control_e", "not_implemented", "vulnerability", 1.0, ["synthetic_pin"])
    synthetic_kb["add_rule"]("synthetic_control_e", "basic", "vulnerability", 0.5, ["synthetic_pin"])
    db.commit()

    assessment = _make_assessment(db, org, user, synthetic_kb["kb_version"].id, [rm_a.id],
                                   control_responses={"synthetic_control_e": "basic"})

    # A second, independent KB version reusing the same code/control_code/
    # maturity_level -- simulating a later Knowledge Base revision.
    kb_version_b = KnowledgeBaseVersion(id=uuid.uuid4(), label=f"tst-{uuid.uuid4().hex[:8]}", is_current=False)
    db.add(kb_version_b)
    db.commit()
    rm_b = RiskModel(
        id=uuid.uuid4(), knowledge_base_version_id=kb_version_b.id,
        code="synthetic_pin",  # same stable code as version A's risk model, per RiskModel.code's own contract
        name="Synthetic Pinned Scenario (v2)", sequence_number=1,
        baseline_tef_min=1.0, baseline_tef_ml=2.0, baseline_tef_max=3.0,
        baseline_vulnerability=0.5,
        baseline_primary_loss_min=1000.0, baseline_primary_loss_ml=2000.0, baseline_primary_loss_max=3000.0,
        baseline_fx_share=0.0, baseline_secondary_probability=0.0,
        baseline_secondary_loss_min=0.0, baseline_secondary_loss_ml=0.0, baseline_secondary_loss_max=0.0,
        baseline_confidence="Medium",
    )
    db.add(rm_b)
    db.flush()
    rule_b = FairMappingRule(
        id=uuid.uuid4(), knowledge_base_version_id=kb_version_b.id,
        control_code="synthetic_control_e", maturity_level="basic",
        target_parameter="vulnerability", adjustment_type="multiplier",
        adjustment_value=0.9,  # deliberately different from version A's 0.5
        rationale="v2 test rule", source_citation="v2 test citation", basis="modelling_judgment",
        tier_description="v2 test tier description",
    )
    db.add(rule_b)
    db.flush()
    db.add(FairMappingRuleApplicability(id=uuid.uuid4(), fair_mapping_rule_id=rule_b.id, risk_model_id=rm_b.id))
    db.commit()

    try:
        ce.calibrate_assessment(db, assessment)
        scenario = db.query(CalibratedScenario).filter_by(assessment_id=assessment.id).one()

        # Must use version A's 0.5, never version B's 0.9.
        assert float(scenario.vulnerability) == pytest.approx(0.5 * 0.5)

        applied = db.query(CalibrationAppliedRule).filter_by(assessment_id=assessment.id).one()
        assert applied.fair_mapping_rule_id == synthetic_kb["rules"][("synthetic_control_e", "basic")].id
        assert applied.fair_mapping_rule_id != rule_b.id
    finally:
        _cleanup_assessment(db, assessment.id)
        db.query(FairMappingRuleApplicability).filter_by(fair_mapping_rule_id=rule_b.id).delete(
            synchronize_session=False
        )
        db.query(FairMappingRule).filter_by(id=rule_b.id).delete(synchronize_session=False)
        db.query(RiskModel).filter_by(id=rm_b.id).delete(synchronize_session=False)
        db.query(KnowledgeBaseVersion).filter_by(id=kb_version_b.id).delete(synchronize_session=False)
        db.commit()
