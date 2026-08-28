"""
Tests for app.routers.assessments (QUAN-37): GET /api/assessments/{id} and
POST /api/assessments/{id}/calibrate.

TestClient-based, matching test_auth.py's dependency-override pattern --
but the `get_db` override yields the SAME outer-transaction/savepoint-
wrapped real-Postgres session test_calibration_engine.py uses (see that
file's `db` fixture docstring for why), not SQLite: these endpoints need
real seeded Knowledge Base data (risk_models, fair_mapping_rules,
applicability) to actually exercise calibration through the real
calibration_engine.py, and the outer transaction is always rolled back
at teardown regardless of pass/fail/error.

Auth is NOT mocked: real JWTs are issued via app.security.
create_access_token and sent as Authorization: Bearer headers, so
get_current_user's real lookup (db.get(User, user_id)) runs unmodified
against the same wrapped session -- only get_db is overridden. The
organisation-membership check in
app.routers.assessments._load_assessment_for_user runs for real, against
real User.memberships relationships loaded from real Postgres. Nothing
about the authorization decision is stubbed.
"""
from __future__ import annotations

import uuid

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import event
from sqlalchemy.orm import Session

from app.assessment_models import (
    Assessment,
    AssessmentRiskModelSelection,
    CalibratedCascadeRule,
    CalibratedCorrelation,
    CalibratedScenario,
    CalibrationAppliedRule,
    CalibrationReview,
)
from app.database import engine, get_db
from app.knowledge_models import FairMappingRule, FairMappingRuleApplicability, KnowledgeBaseVersion, RiskModel
from app.main import app
from app.models import Organisation, OrganisationMembership, Role, User
from app.security import create_access_token, hash_password

REAL_KB_LABEL = "v1.0"


# --- fixtures -----------------------------------------------------------

@pytest.fixture()
def db():
    """Same outer-transaction/savepoint pattern as
    test_calibration_engine.py's `db` fixture -- see that file for the
    full rationale. Always rolled back at teardown."""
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
def client(db):
    def override_get_db():
        yield db

    app.dependency_overrides[get_db] = override_get_db
    yield TestClient(app)
    app.dependency_overrides.clear()


def _make_org_and_user(db, org_name):
    org = Organisation(id=uuid.uuid4(), name=org_name)
    user = User(
        id=uuid.uuid4(), email=f"assess-test-{uuid.uuid4()}@example.invalid",
        hashed_password=hash_password("irrelevant-not-testing-login"), full_name="Assessment Test User",
    )
    db.add(org)
    db.add(user)
    db.commit()
    return org, user


def _add_membership(db, user, org):
    db.add(OrganisationMembership(id=uuid.uuid4(), user_id=user.id, organisation_id=org.id, role=Role.RISK_ANALYST))
    db.commit()


def _auth_headers(user):
    return {"Authorization": f"Bearer {create_access_token(subject=str(user.id))}"}


def _real_kb_version_id(db):
    return db.query(KnowledgeBaseVersion.id).filter(KnowledgeBaseVersion.label == REAL_KB_LABEL).scalar()


def _real_risk_model_id(db, code):
    return db.query(RiskModel.id).filter(RiskModel.code == code).scalar()


def _make_assessment(db, org, user, kb_version_id, risk_model_ids, status="draft"):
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


def _cleanup_assessment(db, assessment_id):
    db.query(CalibrationReview).filter_by(assessment_id=assessment_id).delete(synchronize_session=False)
    db.query(CalibrationAppliedRule).filter_by(assessment_id=assessment_id).delete(synchronize_session=False)
    db.query(CalibratedCascadeRule).filter_by(assessment_id=assessment_id).delete(synchronize_session=False)
    db.query(CalibratedCorrelation).filter_by(assessment_id=assessment_id).delete(synchronize_session=False)
    db.query(CalibratedScenario).filter_by(assessment_id=assessment_id).delete(synchronize_session=False)
    db.query(AssessmentRiskModelSelection).filter_by(assessment_id=assessment_id).delete(synchronize_session=False)
    db.query(Assessment).filter_by(id=assessment_id).delete(synchronize_session=False)
    db.commit()


# --- GET /api/assessments/{id} -------------------------------------------

def test_get_assessment_member_succeeds(client, db):
    org, user = _make_org_and_user(db, "QUAN-37 test org (GET member)")
    _add_membership(db, user, org)
    kb_id = _real_kb_version_id(db)
    ddos_id = _real_risk_model_id(db, "ddos")
    assessment = _make_assessment(db, org, user, kb_id, [ddos_id])
    try:
        resp = client.get(f"/api/assessments/{assessment.id}", headers=_auth_headers(user))
        assert resp.status_code == 200
        body = resp.json()
        assert body == {"id": str(assessment.id), "status": "draft"}
    finally:
        _cleanup_assessment(db, assessment.id)


def test_get_assessment_non_member_forbidden_no_data_leak(client, db):
    org, user = _make_org_and_user(db, "QUAN-37 test org (GET owner)")
    _add_membership(db, user, org)
    kb_id = _real_kb_version_id(db)
    ddos_id = _real_risk_model_id(db, "ddos")
    assessment = _make_assessment(db, org, user, kb_id, [ddos_id])

    _other_org, outsider = _make_org_and_user(db, "QUAN-37 test org (GET outsider, no membership on owner org)")
    try:
        resp = client.get(f"/api/assessments/{assessment.id}", headers=_auth_headers(outsider))
        assert resp.status_code == 403
        body = resp.json()
        # must not reveal assessment data -- only the generic detail message
        assert set(body.keys()) == {"detail"}
        assert "id" not in body
        assert "status" not in body
        assert "draft" not in str(body)
    finally:
        _cleanup_assessment(db, assessment.id)


def test_get_assessment_not_found(client, db):
    org, user = _make_org_and_user(db, "QUAN-37 test org (GET 404)")
    _add_membership(db, user, org)
    resp = client.get(f"/api/assessments/{uuid.uuid4()}", headers=_auth_headers(user))
    assert resp.status_code == 404


# --- POST /api/assessments/{id}/calibrate ---------------------------------

def test_calibrate_member_succeeds(client, db):
    org, user = _make_org_and_user(db, "QUAN-37 test org (POST member)")
    _add_membership(db, user, org)
    kb_id = _real_kb_version_id(db)
    ddos_id = _real_risk_model_id(db, "ddos")
    assessment = _make_assessment(db, org, user, kb_id, [ddos_id])
    try:
        resp = client.post(f"/api/assessments/{assessment.id}/calibrate", headers=_auth_headers(user))
        assert resp.status_code == 200
        body = resp.json()
        assert body == {"id": str(assessment.id), "status": "calibrated"}

        # real side effect actually happened, not just a fake status flip
        scenario = db.query(CalibratedScenario).filter_by(assessment_id=assessment.id).one()
        assert scenario.risk_model_id == ddos_id
    finally:
        _cleanup_assessment(db, assessment.id)


def test_calibrate_non_member_forbidden_no_side_effects(client, db):
    org, user = _make_org_and_user(db, "QUAN-37 test org (POST owner)")
    _add_membership(db, user, org)
    kb_id = _real_kb_version_id(db)
    ddos_id = _real_risk_model_id(db, "ddos")
    assessment = _make_assessment(db, org, user, kb_id, [ddos_id])

    _other_org, outsider = _make_org_and_user(db, "QUAN-37 test org (POST outsider, no membership on owner org)")
    try:
        resp = client.post(f"/api/assessments/{assessment.id}/calibrate", headers=_auth_headers(outsider))
        assert resp.status_code == 403
        body = resp.json()
        assert set(body.keys()) == {"detail"}

        # no side effects: assessment untouched, no calibration output created
        db.refresh(assessment)
        assert assessment.status == "draft"
        assert db.query(CalibratedScenario).filter_by(assessment_id=assessment.id).count() == 0
    finally:
        _cleanup_assessment(db, assessment.id)


def test_calibrate_already_calibrated_returns_409(client, db):
    org, user = _make_org_and_user(db, "QUAN-37 test org (POST 409)")
    _add_membership(db, user, org)
    kb_id = _real_kb_version_id(db)
    ddos_id = _real_risk_model_id(db, "ddos")
    assessment = _make_assessment(db, org, user, kb_id, [ddos_id])
    try:
        first = client.post(f"/api/assessments/{assessment.id}/calibrate", headers=_auth_headers(user))
        assert first.status_code == 200

        second = client.post(f"/api/assessments/{assessment.id}/calibrate", headers=_auth_headers(user))
        assert second.status_code == 409
        # a 409 may legitimately describe the conflict -- confirm it does, but doesn't leak a stack trace
        assert "draft" in second.json()["detail"].lower() or "calibrated" in second.json()["detail"].lower()
    finally:
        _cleanup_assessment(db, assessment.id)


def test_calibrate_not_found(client, db):
    org, user = _make_org_and_user(db, "QUAN-37 test org (POST 404)")
    _add_membership(db, user, org)
    resp = client.post(f"/api/assessments/{uuid.uuid4()}/calibrate", headers=_auth_headers(user))
    assert resp.status_code == 404


def test_calibrate_missing_baseline_returns_generic_500(client, db):
    """Confirms the CalibrationError -> 500 mapping returns a generic
    message, never the internal exception text (which would name the
    specific RiskModel code and column, e.g. "RiskModel 'synthetic_...'
    is missing baseline value for 'baseline_vulnerability'")."""
    org, user = _make_org_and_user(db, "QUAN-37 test org (POST 500)")
    _add_membership(db, user, org)

    kb_version = KnowledgeBaseVersion(id=uuid.uuid4(), label=f"tst-{uuid.uuid4().hex[:8]}", is_current=False)
    db.add(kb_version)
    db.commit()
    rm = RiskModel(
        id=uuid.uuid4(), knowledge_base_version_id=kb_version.id,
        code="synthetic_missing_baseline_http", name="Synthetic Missing Baseline (HTTP test)", sequence_number=1,
        baseline_tef_min=1.0, baseline_tef_ml=2.0, baseline_tef_max=3.0,
        baseline_vulnerability=None,  # the actual defect this test forces
        baseline_primary_loss_min=1000.0, baseline_primary_loss_ml=2000.0, baseline_primary_loss_max=3000.0,
        baseline_fx_share=0.0, baseline_secondary_probability=0.0,
        baseline_secondary_loss_min=0.0, baseline_secondary_loss_ml=0.0, baseline_secondary_loss_max=0.0,
        baseline_confidence="Medium",
    )
    db.add(rm)
    db.commit()

    assessment = _make_assessment(db, org, user, kb_version.id, [rm.id])
    try:
        resp = client.post(f"/api/assessments/{assessment.id}/calibrate", headers=_auth_headers(user))
        assert resp.status_code == 500
        detail = resp.json()["detail"]
        assert detail == "Calibration failed due to a Knowledge Base configuration issue."
        assert "synthetic_missing_baseline_http" not in detail
        assert "baseline_vulnerability" not in detail

        db.refresh(assessment)
        assert assessment.status == "draft"
        assert db.query(CalibratedScenario).filter_by(assessment_id=assessment.id).count() == 0
    finally:
        _cleanup_assessment(db, assessment.id)
        db.query(RiskModel).filter_by(id=rm.id).delete(synchronize_session=False)
        db.query(KnowledgeBaseVersion).filter_by(id=kb_version.id).delete(synchronize_session=False)
        db.commit()


# --- POST /api/assessments/{id}/reviews (QUAN-14 backend slice) ----------

def test_review_approve_member_succeeds(client, db):
    org, user = _make_org_and_user(db, "QUAN-14 test org (review approve member)")
    _add_membership(db, user, org)
    kb_id = _real_kb_version_id(db)
    ddos_id = _real_risk_model_id(db, "ddos")
    assessment = _make_assessment(db, org, user, kb_id, [ddos_id], status="calibrated")
    try:
        resp = client.post(
            f"/api/assessments/{assessment.id}/reviews",
            headers=_auth_headers(user),
            json={"status": "approved", "notes": "reviewed and fine"},
        )
        assert resp.status_code == 200
        assert resp.json() == {"id": str(assessment.id), "status": "approved"}

        review = db.query(CalibrationReview).filter_by(assessment_id=assessment.id).one()
        assert review.status == "approved"
        assert review.reviewed_by == user.id
        assert review.notes == "reviewed and fine"

        db.refresh(assessment)
        assert assessment.status == "approved"
    finally:
        _cleanup_assessment(db, assessment.id)


def test_review_reject_member_succeeds(client, db):
    org, user = _make_org_and_user(db, "QUAN-14 test org (review reject member)")
    _add_membership(db, user, org)
    kb_id = _real_kb_version_id(db)
    ddos_id = _real_risk_model_id(db, "ddos")
    assessment = _make_assessment(db, org, user, kb_id, [ddos_id], status="calibrated")
    try:
        resp = client.post(
            f"/api/assessments/{assessment.id}/reviews",
            headers=_auth_headers(user),
            json={"status": "rejected", "notes": "numbers look off"},
        )
        assert resp.status_code == 200
        assert resp.json() == {"id": str(assessment.id), "status": "draft"}

        review = db.query(CalibrationReview).filter_by(assessment_id=assessment.id).one()
        assert review.status == "rejected"
        assert review.reviewed_by == user.id

        db.refresh(assessment)
        assert assessment.status == "draft"  # sent back to draft, not a new "rejected" state
    finally:
        _cleanup_assessment(db, assessment.id)


def test_review_non_member_forbidden_no_side_effects(client, db):
    org, user = _make_org_and_user(db, "QUAN-14 test org (review owner)")
    _add_membership(db, user, org)
    kb_id = _real_kb_version_id(db)
    ddos_id = _real_risk_model_id(db, "ddos")
    assessment = _make_assessment(db, org, user, kb_id, [ddos_id], status="calibrated")

    _other_org, outsider = _make_org_and_user(db, "QUAN-14 test org (review outsider, no membership on owner org)")
    try:
        resp = client.post(
            f"/api/assessments/{assessment.id}/reviews",
            headers=_auth_headers(outsider),
            json={"status": "approved"},
        )
        assert resp.status_code == 403
        body = resp.json()
        assert set(body.keys()) == {"detail"}

        db.refresh(assessment)
        assert assessment.status == "calibrated"  # untouched
        assert db.query(CalibrationReview).filter_by(assessment_id=assessment.id).count() == 0
    finally:
        _cleanup_assessment(db, assessment.id)


def test_review_not_calibrated_returns_409(client, db):
    org, user = _make_org_and_user(db, "QUAN-14 test org (review 409)")
    _add_membership(db, user, org)
    kb_id = _real_kb_version_id(db)
    ddos_id = _real_risk_model_id(db, "ddos")
    assessment = _make_assessment(db, org, user, kb_id, [ddos_id], status="draft")  # never calibrated
    try:
        resp = client.post(
            f"/api/assessments/{assessment.id}/reviews",
            headers=_auth_headers(user),
            json={"status": "approved"},
        )
        assert resp.status_code == 409

        db.refresh(assessment)
        assert assessment.status == "draft"
        assert db.query(CalibrationReview).filter_by(assessment_id=assessment.id).count() == 0
    finally:
        _cleanup_assessment(db, assessment.id)


def test_review_not_found(client, db):
    org, user = _make_org_and_user(db, "QUAN-14 test org (review 404)")
    _add_membership(db, user, org)
    resp = client.post(
        f"/api/assessments/{uuid.uuid4()}/reviews",
        headers=_auth_headers(user),
        json={"status": "approved"},
    )
    assert resp.status_code == 404


def test_review_invalid_status_returns_422(client, db):
    org, user = _make_org_and_user(db, "QUAN-14 test org (review 422)")
    _add_membership(db, user, org)
    kb_id = _real_kb_version_id(db)
    ddos_id = _real_risk_model_id(db, "ddos")
    assessment = _make_assessment(db, org, user, kb_id, [ddos_id], status="calibrated")
    try:
        resp = client.post(
            f"/api/assessments/{assessment.id}/reviews",
            headers=_auth_headers(user),
            json={"status": "maybe"},
        )
        assert resp.status_code == 422
    finally:
        _cleanup_assessment(db, assessment.id)
