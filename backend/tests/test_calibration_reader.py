"""
Tests for app.calibration_reader (QUAN-39) that are hard to trigger
meaningfully through the HTTP layer -- the data-integrity paths
(inconsistent status/row-count combinations, a derived fraction that
doesn't reconcile with the persisted calibrated value) require
deliberately constructing a broken state, which belongs at the unit
level, not as an HTTP fixture. HTTP-layer coverage (the happy paths,
auth boundary, 404s, cascade/correlation, recalibration, read-only
proof) lives in test_assessments.py.

Same real-Postgres, outer-transaction/savepoint-wrapped pattern as
test_calibration_engine.py / test_review_gate.py.
"""
from __future__ import annotations

import uuid

import pytest
from sqlalchemy import event
from sqlalchemy.orm import Session

from app import calibration_reader as cr
from app.assessment_models import Assessment, AssessmentRiskModelSelection, CalibratedScenario
from app.database import engine
from app.knowledge_models import KnowledgeBaseVersion, RiskModel
from app.models import Organisation, User


@pytest.fixture()
def db():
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
    org = Organisation(id=uuid.uuid4(), name="QUAN-39 calibration_reader test org")
    user = User(
        id=uuid.uuid4(), email=f"reader-test-{uuid.uuid4()}@example.invalid",
        hashed_password="x", full_name="Calibration Reader Test User",
    )
    db.add(org)
    db.add(user)
    db.commit()
    return org, user


def _make_kb_and_risk_model(db):
    kb_version = KnowledgeBaseVersion(id=uuid.uuid4(), label=f"tst-{uuid.uuid4().hex[:8]}", is_current=False)
    db.add(kb_version)
    db.commit()
    rm = RiskModel(
        id=uuid.uuid4(), knowledge_base_version_id=kb_version.id,
        code="synthetic_reader_test", name="Synthetic Reader Test Scenario", sequence_number=1,
        baseline_tef_min=1.0, baseline_tef_ml=2.0, baseline_tef_max=3.0,
        baseline_vulnerability=0.5,
        baseline_primary_loss_min=1000.0, baseline_primary_loss_ml=2000.0, baseline_primary_loss_max=3000.0,
        baseline_fx_share=0.0, baseline_secondary_probability=0.0,
        baseline_secondary_loss_min=0.0, baseline_secondary_loss_ml=0.0, baseline_secondary_loss_max=0.0,
        baseline_confidence="Medium",
    )
    db.add(rm)
    db.commit()
    return kb_version, rm


def _make_assessment(db, org, user, kb_version_id, risk_model_ids, status):
    assessment = Assessment(
        id=uuid.uuid4(), organisation_id=org.id, knowledge_base_version_id=kb_version_id,
        status=status, created_by=user.id,
    )
    db.add(assessment)
    for rm_id in risk_model_ids:
        db.add(AssessmentRiskModelSelection(id=uuid.uuid4(), assessment_id=assessment.id, risk_model_id=rm_id))
    db.commit()
    db.refresh(assessment)
    return assessment


def test_target_parameter_api_names_centralized_and_complete():
    assert cr.TARGET_PARAMETER_API_NAMES == {
        "vulnerability": "vulnerability",
        "tef": "tef",
        "primary_loss_ml": "primary_loss",
    }


def test_draft_with_no_calibration_raises_no_calibration_exists(db, org_and_user):
    org, user = org_and_user
    kb_version, rm = _make_kb_and_risk_model(db)
    assessment = _make_assessment(db, org, user, kb_version.id, [rm.id], status="draft")

    with pytest.raises(cr.NoCalibrationExistsError):
        cr.get_assessment_calibration(db, assessment)


def test_non_draft_status_with_zero_rows_raises_inconsistent_state(db, org_and_user):
    """Deliberately constructs the broken state directly (bypassing
    calibration_engine.py entirely, which would never produce this
    combination) -- status says calibration happened, but no
    CalibratedScenario rows exist."""
    org, user = org_and_user
    kb_version, rm = _make_kb_and_risk_model(db)
    assessment = _make_assessment(db, org, user, kb_version.id, [rm.id], status="calibrated")

    with pytest.raises(cr.InconsistentCalibrationStateError):
        cr.get_assessment_calibration(db, assessment)


def test_derived_fraction_mismatch_raises_inconsistent_state(db, org_and_user):
    """Deliberately writes a CalibratedScenario.vulnerability value that
    does NOT equal baseline * (product of contributing rules'
    adjustment_values) -- proves the reader treats a mismatch as a
    data-integrity problem rather than silently trusting or reconciling
    it. No FairMappingRule/calibration_applied_rules row is created here
    at all (contributing_rules == [] -> fraction == 1.0), so the
    persisted vulnerability MUST equal the baseline exactly for
    consistency; deliberately setting it to something else must raise."""
    org, user = org_and_user
    kb_version, rm = _make_kb_and_risk_model(db)
    assessment = _make_assessment(db, org, user, kb_version.id, [rm.id], status="calibrated")

    db.add(CalibratedScenario(
        id=uuid.uuid4(), assessment_id=assessment.id, risk_model_id=rm.id, sequence_number=1,
        tef_min=1.0, tef_ml=2.0, tef_max=3.0,
        vulnerability=0.999,  # WRONG: baseline is 0.5, fraction is 1.0 (no contributing rules) -> should be 0.5
        primary_loss_min=1000.0, primary_loss_ml=2000.0, primary_loss_max=3000.0,
        fx_share=0.0, secondary_probability=0.0,
        secondary_loss_min=0.0, secondary_loss_ml=0.0, secondary_loss_max=0.0,
        confidence="Medium",
    ))
    db.commit()

    with pytest.raises(cr.InconsistentCalibrationStateError):
        cr.get_assessment_calibration(db, assessment)


def test_no_contributing_rules_gives_fraction_one_and_empty_list(db, org_and_user):
    org, user = org_and_user
    kb_version, rm = _make_kb_and_risk_model(db)
    assessment = _make_assessment(db, org, user, kb_version.id, [rm.id], status="calibrated")

    db.add(CalibratedScenario(
        id=uuid.uuid4(), assessment_id=assessment.id, risk_model_id=rm.id, sequence_number=1,
        tef_min=1.0, tef_ml=2.0, tef_max=3.0,
        vulnerability=0.5,  # exactly baseline -- consistent with fraction 1.0
        primary_loss_min=1000.0, primary_loss_ml=2000.0, primary_loss_max=3000.0,
        fx_share=0.0, secondary_probability=0.0,
        secondary_loss_min=0.0, secondary_loss_ml=0.0, secondary_loss_max=0.0,
        confidence="Medium",
    ))
    db.commit()

    result = cr.get_assessment_calibration(db, assessment)
    vuln = next(p for p in result.scenarios[0].parameters if p.target_parameter == "vulnerability")
    assert vuln.residual_exposure_fraction == pytest.approx(1.0)
    assert vuln.contributing_rules == []
