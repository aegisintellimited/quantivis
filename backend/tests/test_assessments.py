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
    AssessmentControlResponse,
    AssessmentRiskModelSelection,
    CalibratedCascadeRule,
    CalibratedCorrelation,
    CalibratedScenario,
    CalibrationAppliedRule,
    CalibrationReview,
)
from app.database import engine, get_db
from app.knowledge_models import (
    CascadeRuleDefault,
    CorrelationDefault,
    FairMappingRule,
    FairMappingRuleApplicability,
    KnowledgeBaseVersion,
    RiskModel,
)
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


def _add_membership(db, user, org, role=Role.RISK_ANALYST):
    db.add(OrganisationMembership(id=uuid.uuid4(), user_id=user.id, organisation_id=org.id, role=role))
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
    from app.assessment_models import AssessmentControlResponse

    db.query(CalibrationReview).filter_by(assessment_id=assessment_id).delete(synchronize_session=False)
    db.query(CalibrationAppliedRule).filter_by(assessment_id=assessment_id).delete(synchronize_session=False)
    db.query(CalibratedCascadeRule).filter_by(assessment_id=assessment_id).delete(synchronize_session=False)
    db.query(CalibratedCorrelation).filter_by(assessment_id=assessment_id).delete(synchronize_session=False)
    db.query(CalibratedScenario).filter_by(assessment_id=assessment_id).delete(synchronize_session=False)
    db.query(AssessmentControlResponse).filter_by(assessment_id=assessment_id).delete(synchronize_session=False)
    db.query(AssessmentRiskModelSelection).filter_by(assessment_id=assessment_id).delete(synchronize_session=False)
    db.query(Assessment).filter_by(id=assessment_id).delete(synchronize_session=False)
    db.commit()


# --- POST /api/assessments (QUAN-40) --------------------------------------

def test_create_assessment_member_succeeds(client, db):
    org, user = _make_org_and_user(db, "QUAN-40 test org (POST create member)")
    _add_membership(db, user, org)
    kb_id = _real_kb_version_id(db)
    expected_risk_model_count = db.query(RiskModel).filter(RiskModel.knowledge_base_version_id == kb_id).count()

    resp = client.post(
        "/api/assessments",
        json={"organisation_id": str(org.id)},
        headers=_auth_headers(user),
    )
    try:
        assert resp.status_code == 201
        body = resp.json()
        assert body["status"] == "draft"
        assessment_id = uuid.UUID(body["id"])

        db.expire_all()
        assessment = db.get(Assessment, assessment_id)
        assert assessment is not None
        assert assessment.knowledge_base_version_id == kb_id
        assert assessment.organisation_id == org.id
        assert assessment.created_by == user.id

        selection_count = (
            db.query(AssessmentRiskModelSelection)
            .filter(AssessmentRiskModelSelection.assessment_id == assessment_id)
            .count()
        )
        assert selection_count == expected_risk_model_count
        assert expected_risk_model_count > 0
    finally:
        if resp.status_code == 201:
            _cleanup_assessment(db, uuid.UUID(resp.json()["id"]))


def test_create_assessment_non_member_forbidden_no_side_effects(client, db):
    org, _owner = _make_org_and_user(db, "QUAN-40 test org (POST create owner)")
    _other_org, outsider = _make_org_and_user(db, "QUAN-40 test org (POST create outsider)")

    before_count = db.query(Assessment).filter(Assessment.organisation_id == org.id).count()

    resp = client.post(
        "/api/assessments",
        json={"organisation_id": str(org.id)},
        headers=_auth_headers(outsider),
    )
    assert resp.status_code == 403
    body = resp.json()
    assert set(body.keys()) == {"detail"}

    after_count = db.query(Assessment).filter(Assessment.organisation_id == org.id).count()
    assert after_count == before_count


def test_create_assessment_organisation_not_found(client, db):
    _org, user = _make_org_and_user(db, "QUAN-40 test org (POST create 404 caller)")
    resp = client.post(
        "/api/assessments",
        json={"organisation_id": str(uuid.uuid4())},
        headers=_auth_headers(user),
    )
    assert resp.status_code == 404


def test_create_assessment_missing_organisation_id_returns_422(client, db):
    _org, user = _make_org_and_user(db, "QUAN-40 test org (POST create 422 caller)")
    resp = client.post("/api/assessments", json={}, headers=_auth_headers(user))
    assert resp.status_code == 422


# --- GET /api/assessments?organisation_id=... (QUAN-48) -------------------

def test_list_assessments_returns_only_the_callers_own_org_assessments(client, db):
    """Proves org isolation both directions -- not just 'my org's
    assessments appear', but 'the other org's assessments never do',
    with real rows on both sides."""
    org_a, user_a = _make_org_and_user(db, "QUAN-48 test org A (list isolation)")
    _add_membership(db, user_a, org_a)
    org_b, user_b = _make_org_and_user(db, "QUAN-48 test org B (list isolation)")
    _add_membership(db, user_b, org_b)
    kb_id = _real_kb_version_id(db)
    ddos_id = _real_risk_model_id(db, "ddos")

    assessment_a = _make_assessment(db, org_a, user_a, kb_id, [ddos_id])
    assessment_b = _make_assessment(db, org_b, user_b, kb_id, [ddos_id])
    try:
        resp_a = client.get(f"/api/assessments?organisation_id={org_a.id}", headers=_auth_headers(user_a))
        assert resp_a.status_code == 200, resp_a.text
        ids_a = {a["id"] for a in resp_a.json()}
        assert ids_a == {str(assessment_a.id)}
        assert str(assessment_b.id) not in ids_a

        resp_b = client.get(f"/api/assessments?organisation_id={org_b.id}", headers=_auth_headers(user_b))
        assert resp_b.status_code == 200, resp_b.text
        ids_b = {a["id"] for a in resp_b.json()}
        assert ids_b == {str(assessment_b.id)}
        assert str(assessment_a.id) not in ids_b
    finally:
        _cleanup_assessment(db, assessment_a.id)
        _cleanup_assessment(db, assessment_b.id)


def test_list_assessments_includes_status_and_created_at(client, db):
    org, user = _make_org_and_user(db, "QUAN-48 test org (list shape)")
    _add_membership(db, user, org)
    kb_id = _real_kb_version_id(db)
    ddos_id = _real_risk_model_id(db, "ddos")
    assessment = _make_assessment(db, org, user, kb_id, [ddos_id])
    try:
        resp = client.get(f"/api/assessments?organisation_id={org.id}", headers=_auth_headers(user))
        assert resp.status_code == 200, resp.text
        body = resp.json()
        assert len(body) == 1
        assert body[0]["id"] == str(assessment.id)
        assert body[0]["status"] == "draft"
        assert body[0]["created_at"]
    finally:
        _cleanup_assessment(db, assessment.id)


def test_list_assessments_non_member_forbidden(client, db):
    org, _owner = _make_org_and_user(db, "QUAN-48 test org (list owner)")
    _other_org, outsider = _make_org_and_user(db, "QUAN-48 test org (list outsider)")

    resp = client.get(f"/api/assessments?organisation_id={org.id}", headers=_auth_headers(outsider))
    assert resp.status_code == 403
    assert set(resp.json().keys()) == {"detail"}


@pytest.mark.parametrize("role", [Role.RISK_ANALYST, Role.CISO, Role.EXECUTIVE, Role.ADMINISTRATOR])
def test_list_assessments_all_four_roles_succeed(client, db, role):
    """QUAN-48 policy: listing is informational, not an operator action
    -- same tier as GET /calibration and GET /simulations/latest, all
    four roles allowed."""
    org, user = _make_org_and_user(db, f"QUAN-48 test org (list {role.value} allowed)")
    _add_membership(db, user, org, role=role)
    resp = client.get(f"/api/assessments?organisation_id={org.id}", headers=_auth_headers(user))
    assert resp.status_code == 200, resp.text


def test_list_assessments_missing_organisation_id_returns_422(client, db):
    _org, user = _make_org_and_user(db, "QUAN-48 test org (list 422)")
    resp = client.get("/api/assessments", headers=_auth_headers(user))
    assert resp.status_code == 422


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


# --- GET /api/assessments/{id}/controls, PUT .../control-responses (QUAN-12) --

REAL_CONTROL_CODES = {
    "edr", "incident_response_plan", "mdr", "mfa", "offline_immutable_backups",
    "pam", "secure_email_gateway", "security_awareness_training", "siem", "waf",
}


def test_controls_member_succeeds(client, db):
    org, user = _make_org_and_user(db, "QUAN-12 test org (GET controls member)")
    _add_membership(db, user, org)
    kb_id = _real_kb_version_id(db)
    assessment = _make_assessment(db, org, user, kb_id, [])
    try:
        resp = client.get(f"/api/assessments/{assessment.id}/controls", headers=_auth_headers(user))
        assert resp.status_code == 200, resp.text
        body = resp.json()
        assert {c["code"] for c in body} == REAL_CONTROL_CODES
        assert all(c["current_maturity_level"] is None for c in body)
        assert all(c["name"] for c in body)
    finally:
        _cleanup_assessment(db, assessment.id)


def test_controls_non_member_forbidden_no_data_leak(client, db):
    org, user = _make_org_and_user(db, "QUAN-12 test org (GET controls owner)")
    _add_membership(db, user, org)
    kb_id = _real_kb_version_id(db)
    assessment = _make_assessment(db, org, user, kb_id, [])

    _other_org, outsider = _make_org_and_user(db, "QUAN-12 test org (GET controls outsider)")
    try:
        resp = client.get(f"/api/assessments/{assessment.id}/controls", headers=_auth_headers(outsider))
        assert resp.status_code == 403
        assert set(resp.json().keys()) == {"detail"}
    finally:
        _cleanup_assessment(db, assessment.id)


def test_controls_executive_role_forbidden(client, db):
    """QUAN-38 policy, QUAN-12 investigation's own recommendation:
    unlike the calibration/simulation read endpoints, this GET exposes a
    blank input form, not a computed result -- EXECUTIVE is excluded
    from this GET too, not just the PUT."""
    org, user = _make_org_and_user(db, "QUAN-12 test org (GET controls executive)")
    _add_membership(db, user, org, role=Role.EXECUTIVE)
    kb_id = _real_kb_version_id(db)
    assessment = _make_assessment(db, org, user, kb_id, [])
    try:
        resp = client.get(f"/api/assessments/{assessment.id}/controls", headers=_auth_headers(user))
        assert resp.status_code == 403
        assert resp.json() == {"detail": "You do not have permission to perform this action."}
    finally:
        _cleanup_assessment(db, assessment.id)


def test_control_responses_put_succeeds_and_persists(client, db):
    org, user = _make_org_and_user(db, "QUAN-12 test org (PUT succeeds)")
    _add_membership(db, user, org)
    kb_id = _real_kb_version_id(db)
    assessment = _make_assessment(db, org, user, kb_id, [])
    try:
        resp = client.put(
            f"/api/assessments/{assessment.id}/control-responses",
            json={"responses": [{"control_code": "mfa", "maturity_level": "basic"}]},
            headers=_auth_headers(user),
        )
        assert resp.status_code == 200, resp.text
        by_code = {c["code"]: c["current_maturity_level"] for c in resp.json()}
        assert by_code["mfa"] == "basic"

        row = db.query(AssessmentControlResponse).filter_by(assessment_id=assessment.id, control_code="mfa").one()
        assert row.maturity_level == "basic"
    finally:
        _cleanup_assessment(db, assessment.id)


def test_control_responses_put_resubmission_replaces_not_duplicates(client, db):
    org, user = _make_org_and_user(db, "QUAN-12 test org (PUT resubmit)")
    _add_membership(db, user, org)
    kb_id = _real_kb_version_id(db)
    assessment = _make_assessment(db, org, user, kb_id, [])
    try:
        first = client.put(
            f"/api/assessments/{assessment.id}/control-responses",
            json={"responses": [{"control_code": "mfa", "maturity_level": "basic"}]},
            headers=_auth_headers(user),
        )
        assert first.status_code == 200

        second = client.put(
            f"/api/assessments/{assessment.id}/control-responses",
            json={"responses": [{"control_code": "mfa", "maturity_level": "advanced"}]},
            headers=_auth_headers(user),
        )
        assert second.status_code == 200

        rows = db.query(AssessmentControlResponse).filter_by(assessment_id=assessment.id, control_code="mfa").all()
        assert len(rows) == 1
        assert rows[0].maturity_level == "advanced"
    finally:
        _cleanup_assessment(db, assessment.id)


def test_control_responses_put_non_member_forbidden_no_side_effects(client, db):
    org, user = _make_org_and_user(db, "QUAN-12 test org (PUT owner)")
    _add_membership(db, user, org)
    kb_id = _real_kb_version_id(db)
    assessment = _make_assessment(db, org, user, kb_id, [])

    _other_org, outsider = _make_org_and_user(db, "QUAN-12 test org (PUT outsider)")
    try:
        resp = client.put(
            f"/api/assessments/{assessment.id}/control-responses",
            json={"responses": [{"control_code": "mfa", "maturity_level": "basic"}]},
            headers=_auth_headers(outsider),
        )
        assert resp.status_code == 403
        assert db.query(AssessmentControlResponse).filter_by(assessment_id=assessment.id).count() == 0
    finally:
        _cleanup_assessment(db, assessment.id)


def test_control_responses_put_executive_role_forbidden_no_side_effects(client, db):
    org, user = _make_org_and_user(db, "QUAN-12 test org (PUT executive)")
    _add_membership(db, user, org, role=Role.EXECUTIVE)
    kb_id = _real_kb_version_id(db)
    assessment = _make_assessment(db, org, user, kb_id, [])
    try:
        resp = client.put(
            f"/api/assessments/{assessment.id}/control-responses",
            json={"responses": [{"control_code": "mfa", "maturity_level": "basic"}]},
            headers=_auth_headers(user),
        )
        assert resp.status_code == 403
        assert resp.json() == {"detail": "You do not have permission to perform this action."}
        assert db.query(AssessmentControlResponse).filter_by(assessment_id=assessment.id).count() == 0
    finally:
        _cleanup_assessment(db, assessment.id)


def test_control_responses_put_ciso_role_succeeds(client, db):
    org, user = _make_org_and_user(db, "QUAN-12 test org (PUT ciso)")
    _add_membership(db, user, org, role=Role.CISO)
    kb_id = _real_kb_version_id(db)
    assessment = _make_assessment(db, org, user, kb_id, [])
    try:
        resp = client.put(
            f"/api/assessments/{assessment.id}/control-responses",
            json={"responses": [{"control_code": "mfa", "maturity_level": "basic"}]},
            headers=_auth_headers(user),
        )
        assert resp.status_code == 200, resp.text
    finally:
        _cleanup_assessment(db, assessment.id)


def test_control_responses_put_non_draft_returns_409_no_side_effects(client, db):
    org, user = _make_org_and_user(db, "QUAN-12 test org (PUT non-draft)")
    _add_membership(db, user, org)
    kb_id = _real_kb_version_id(db)
    ddos_id = _real_risk_model_id(db, "ddos")
    assessment = _make_assessment(db, org, user, kb_id, [ddos_id])
    try:
        calib = client.post(f"/api/assessments/{assessment.id}/calibrate", headers=_auth_headers(user))
        assert calib.status_code == 200

        resp = client.put(
            f"/api/assessments/{assessment.id}/control-responses",
            json={"responses": [{"control_code": "mfa", "maturity_level": "basic"}]},
            headers=_auth_headers(user),
        )
        assert resp.status_code == 409, resp.text
        assert "draft" in resp.json()["detail"]
        assert db.query(AssessmentControlResponse).filter_by(assessment_id=assessment.id).count() == 0
    finally:
        _cleanup_assessment(db, assessment.id)


def test_control_responses_put_unknown_control_code_returns_422_no_side_effects(client, db):
    org, user = _make_org_and_user(db, "QUAN-12 test org (PUT unknown code)")
    _add_membership(db, user, org)
    kb_id = _real_kb_version_id(db)
    assessment = _make_assessment(db, org, user, kb_id, [])
    try:
        resp = client.put(
            f"/api/assessments/{assessment.id}/control-responses",
            json={"responses": [{"control_code": "not_a_real_control", "maturity_level": "basic"}]},
            headers=_auth_headers(user),
        )
        assert resp.status_code == 422, resp.text
        assert db.query(AssessmentControlResponse).filter_by(assessment_id=assessment.id).count() == 0
    finally:
        _cleanup_assessment(db, assessment.id)


def test_control_responses_put_invalid_maturity_level_returns_422(client, db):
    org, user = _make_org_and_user(db, "QUAN-12 test org (PUT invalid level)")
    _add_membership(db, user, org)
    kb_id = _real_kb_version_id(db)
    assessment = _make_assessment(db, org, user, kb_id, [])
    try:
        resp = client.put(
            f"/api/assessments/{assessment.id}/control-responses",
            json={"responses": [{"control_code": "mfa", "maturity_level": "expert"}]},
            headers=_auth_headers(user),
        )
        assert resp.status_code == 422, resp.text
        assert db.query(AssessmentControlResponse).filter_by(assessment_id=assessment.id).count() == 0
    finally:
        _cleanup_assessment(db, assessment.id)


def test_calibration_picks_up_real_explicit_answers_via_real_http(client, db):
    """THE proof this whole ticket exists for -- closing QUAN-42's
    long-standing gap. Real HTTP, start to finish: submit a real
    explicit answer for one of ransomware/primary_loss_ml's real 5
    contributing controls (siem), calibrate for real, then read the
    real persisted calibration detail and confirm siem's answer_source
    is "explicit" while the other 4 (never answered) are still
    "defaulted_unanswered" -- not a synthetic prop, the actual pipeline."""
    org, user = _make_org_and_user(db, "QUAN-12 test org (explicit answers)")
    _add_membership(db, user, org)
    kb_id = _real_kb_version_id(db)
    ransomware_id = _real_risk_model_id(db, "ransomware")
    assessment = _make_assessment(db, org, user, kb_id, [ransomware_id])
    try:
        put_resp = client.put(
            f"/api/assessments/{assessment.id}/control-responses",
            json={"responses": [{"control_code": "siem", "maturity_level": "advanced"}]},
            headers=_auth_headers(user),
        )
        assert put_resp.status_code == 200, put_resp.text

        calib_resp = client.post(f"/api/assessments/{assessment.id}/calibrate", headers=_auth_headers(user))
        assert calib_resp.status_code == 200, calib_resp.text

        detail_resp = client.get(f"/api/assessments/{assessment.id}/calibration", headers=_auth_headers(user))
        assert detail_resp.status_code == 200, detail_resp.text
        body = detail_resp.json()

        ransomware = next(s for s in body["scenarios"] if s["code"] == "ransomware")
        primary_loss = next(p for p in ransomware["parameters"] if p["target_parameter"] == "primary_loss")
        by_control = {r["control_code"]: r["answer_source"] for r in primary_loss["contributing_rules"]}

        assert by_control["siem"] == "explicit"
        for other_code in ("edr", "incident_response_plan", "mdr", "offline_immutable_backups"):
            assert by_control[other_code] == "defaulted_unanswered"
    finally:
        _cleanup_assessment(db, assessment.id)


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


# --- POST /api/assessments/{id}/calibrate -- QUAN-38 role authorization --

def test_calibrate_executive_role_forbidden_no_side_effects(client, db):
    """QUAN-38 policy: calibrate is a mutating/operator action -- EXECUTIVE
    is a read/consumer role and must not be able to trigger it."""
    org, user = _make_org_and_user(db, "QUAN-38 test org (calibrate executive forbidden)")
    _add_membership(db, user, org, role=Role.EXECUTIVE)
    kb_id = _real_kb_version_id(db)
    ddos_id = _real_risk_model_id(db, "ddos")
    assessment = _make_assessment(db, org, user, kb_id, [ddos_id])
    try:
        resp = client.post(f"/api/assessments/{assessment.id}/calibrate", headers=_auth_headers(user))
        assert resp.status_code == 403
        body = resp.json()
        assert body == {"detail": "You do not have permission to perform this action."}
        # no role enumeration in the response
        assert "executive" not in str(body).lower()
        assert "risk_analyst" not in str(body).lower()
        assert "ciso" not in str(body).lower()
        assert "administrator" not in str(body).lower()

        db.refresh(assessment)
        assert assessment.status == "draft"
        assert db.query(CalibratedScenario).filter_by(assessment_id=assessment.id).count() == 0
    finally:
        _cleanup_assessment(db, assessment.id)


def test_calibrate_ciso_role_succeeds(client, db):
    """QUAN-38 policy: CISO is an allowed operator role for calibrate."""
    org, user = _make_org_and_user(db, "QUAN-38 test org (calibrate ciso allowed)")
    _add_membership(db, user, org, role=Role.CISO)
    kb_id = _real_kb_version_id(db)
    ddos_id = _real_risk_model_id(db, "ddos")
    assessment = _make_assessment(db, org, user, kb_id, [ddos_id])
    try:
        resp = client.post(f"/api/assessments/{assessment.id}/calibrate", headers=_auth_headers(user))
        assert resp.status_code == 200
        scenario = db.query(CalibratedScenario).filter_by(assessment_id=assessment.id).one()
        assert scenario.risk_model_id == ddos_id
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


# --- POST /api/assessments/{id}/reviews -- QUAN-38 role authorization ----

def test_review_executive_role_forbidden_no_side_effects(client, db):
    """QUAN-38 policy: reviews (approve/reject) is a mutating/operator
    action -- EXECUTIVE must not be able to submit a review decision."""
    org, user = _make_org_and_user(db, "QUAN-38 test org (review executive forbidden)")
    _add_membership(db, user, org, role=Role.EXECUTIVE)
    kb_id = _real_kb_version_id(db)
    ddos_id = _real_risk_model_id(db, "ddos")
    assessment = _make_assessment(db, org, user, kb_id, [ddos_id], status="calibrated")
    try:
        resp = client.post(
            f"/api/assessments/{assessment.id}/reviews",
            headers=_auth_headers(user),
            json={"status": "approved"},
        )
        assert resp.status_code == 403
        body = resp.json()
        assert body == {"detail": "You do not have permission to perform this action."}
        assert "executive" not in str(body).lower()

        db.refresh(assessment)
        assert assessment.status == "calibrated"  # untouched
        assert db.query(CalibrationReview).filter_by(assessment_id=assessment.id).count() == 0
    finally:
        _cleanup_assessment(db, assessment.id)


def test_review_ciso_role_succeeds(client, db):
    """QUAN-38 policy, and the explicit governance decision from ADR-006:
    CISO is one of the two named legitimate reviewers."""
    org, user = _make_org_and_user(db, "QUAN-38 test org (review ciso allowed)")
    _add_membership(db, user, org, role=Role.CISO)
    kb_id = _real_kb_version_id(db)
    ddos_id = _real_risk_model_id(db, "ddos")
    assessment = _make_assessment(db, org, user, kb_id, [ddos_id], status="calibrated")
    try:
        resp = client.post(
            f"/api/assessments/{assessment.id}/reviews",
            headers=_auth_headers(user),
            json={"status": "approved"},
        )
        assert resp.status_code == 200
        db.refresh(assessment)
        assert assessment.status == "approved"
    finally:
        _cleanup_assessment(db, assessment.id)


def test_review_risk_analyst_role_succeeds_governance_decision(client, db):
    """Explicit governance decision (QUAN-38, grounded in ADR-006's own
    text: "the one place a Risk Analyst or CISO catches a bad
    calibration") -- RISK_ANALYST is deliberately allowed to
    approve/reject, not just CISO. This is intentional, not an
    oversight to be silently narrowed later."""
    org, user = _make_org_and_user(db, "QUAN-38 test org (review risk_analyst allowed)")
    _add_membership(db, user, org, role=Role.RISK_ANALYST)
    kb_id = _real_kb_version_id(db)
    ddos_id = _real_risk_model_id(db, "ddos")
    assessment = _make_assessment(db, org, user, kb_id, [ddos_id], status="calibrated")
    try:
        resp = client.post(
            f"/api/assessments/{assessment.id}/reviews",
            headers=_auth_headers(user),
            json={"status": "approved"},
        )
        assert resp.status_code == 200
        db.refresh(assessment)
        assert assessment.status == "approved"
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


# --- GET /api/assessments/{id}/calibration (QUAN-39) ----------------------

def test_read_calibration_member_full_structure_ransomware(client, db):
    """Comprehensive: covers structure, scenario identity, exact persisted
    FAIR values, all contributing rules, answer_source split, basis split,
    the real 5-control primary_loss collision, per-parameter independence,
    and per-parameter residual_exposure_fraction -- using the same real
    ransomware setup as test_calibration_engine.py's own hand-computed
    test (backups/edr/siem/mdr/incident_response_plan all Advanced;
    vulnerability/tef controls left unanswered)."""
    org, user = _make_org_and_user(db, "QUAN-39 test org (full structure)")
    _add_membership(db, user, org)
    kb_id = _real_kb_version_id(db)
    ransomware_id = _real_risk_model_id(db, "ransomware")
    assessment = _make_assessment(db, org, user, kb_id, [ransomware_id])

    # answer the 5 primary_loss_ml controls explicitly; leave the
    # vulnerability (mfa/sat/pam) and tef (secure_email_gateway) controls
    # unanswered so both answer_source values appear in one response
    for control_code, maturity in (
        ("offline_immutable_backups", "advanced"),
        ("edr", "advanced"),
        ("siem", "advanced"),
        ("mdr", "advanced"),
        ("incident_response_plan", "advanced"),
    ):
        from app.assessment_models import AssessmentControlResponse
        db.add(AssessmentControlResponse(
            id=uuid.uuid4(), assessment_id=assessment.id, control_code=control_code, maturity_level=maturity,
        ))
    db.commit()

    try:
        calibrate_resp = client.post(f"/api/assessments/{assessment.id}/calibrate", headers=_auth_headers(user))
        assert calibrate_resp.status_code == 200

        resp = client.get(f"/api/assessments/{assessment.id}/calibration", headers=_auth_headers(user))
        assert resp.status_code == 200
        body = resp.json()

        assert body["assessment_id"] == str(assessment.id)
        assert body["status"] == "calibrated"
        assert body["cascades"] == []       # ransomware selected alone -- no cascade has both endpoints selected
        assert body["correlations"] == []   # same reasoning
        assert len(body["scenarios"]) == 1

        scenario = body["scenarios"][0]
        assert scenario["code"] == "ransomware"
        assert scenario["name"] == "Ransomware / destructive malware"
        assert scenario["sequence_number"] == 3
        assert scenario["confidence"] == "Medium"

        params = {p["target_parameter"]: p for p in scenario["parameters"]}
        assert set(params.keys()) == {"vulnerability", "tef", "primary_loss"}  # API names, not DB names

        # vulnerability: no answered controls -> fraction 1.0, baseline == calibrated
        vuln = params["vulnerability"]
        assert vuln["baseline"] == {"value": pytest.approx(0.1)}
        assert vuln["calibrated"] == {"value": pytest.approx(0.1)}
        assert vuln["residual_exposure_fraction"] == pytest.approx(1.0)
        vuln_controls = {r["control_code"] for r in vuln["contributing_rules"]}
        assert vuln_controls == {"mfa", "security_awareness_training", "pam"}
        assert all(r["answer_source"] == "defaulted_unanswered" for r in vuln["contributing_rules"])
        assert all(r["adjustment_value"] == pytest.approx(1.0) for r in vuln["contributing_rules"])

        # tef: same story, one defaulted control
        tef = params["tef"]
        assert tef["residual_exposure_fraction"] == pytest.approx(1.0)
        assert len(tef["contributing_rules"]) == 1
        assert tef["contributing_rules"][0]["control_code"] == "secure_email_gateway"
        assert tef["contributing_rules"][0]["answer_source"] == "defaulted_unanswered"

        # primary_loss: the real 5-control collision, all explicit, exact fraction and exact absolute values
        ploss = params["primary_loss"]
        expected_fraction = 0.25 * 0.45 * 0.55 * 0.35 * 0.5
        assert expected_fraction == pytest.approx(0.010828125)
        assert ploss["residual_exposure_fraction"] == pytest.approx(expected_fraction)
        assert ploss["baseline"] == {
            "min": pytest.approx(100_000_000), "ml": pytest.approx(300_000_000), "max": pytest.approx(1_000_000_000),
        }
        assert ploss["calibrated"]["min"] == pytest.approx(100_000_000 * expected_fraction)
        assert ploss["calibrated"]["ml"] == pytest.approx(300_000_000 * expected_fraction)
        assert ploss["calibrated"]["max"] == pytest.approx(1_000_000_000 * expected_fraction)

        assert len(ploss["contributing_rules"]) == 5
        rules_by_code = {r["control_code"]: r for r in ploss["contributing_rules"]}
        assert set(rules_by_code) == {"offline_immutable_backups", "edr", "siem", "mdr", "incident_response_plan"}
        assert all(r["answer_source"] == "explicit" for r in rules_by_code.values())
        for code in ("offline_immutable_backups", "edr"):
            assert rules_by_code[code]["basis"] == "cited_research"
        for code in ("siem", "mdr", "incident_response_plan"):
            assert rules_by_code[code]["basis"] == "modelling_judgment"
        assert rules_by_code["offline_immutable_backups"]["adjustment_value"] == pytest.approx(0.25)
        assert rules_by_code["edr"]["adjustment_value"] == pytest.approx(0.45)
        assert rules_by_code["siem"]["adjustment_value"] == pytest.approx(0.55)
        assert rules_by_code["mdr"]["adjustment_value"] == pytest.approx(0.35)
        assert rules_by_code["incident_response_plan"]["adjustment_value"] == pytest.approx(0.5)
        # every contributing rule row carries a real fair_mapping_rule_id
        for r in ploss["contributing_rules"]:
            uuid.UUID(r["fair_mapping_rule_id"])  # doesn't raise
    finally:
        _cleanup_assessment(db, assessment.id)


def test_read_calibration_non_member_forbidden_no_data_leak(client, db):
    org, user = _make_org_and_user(db, "QUAN-39 test org (GET calib owner)")
    _add_membership(db, user, org)
    kb_id = _real_kb_version_id(db)
    ddos_id = _real_risk_model_id(db, "ddos")
    assessment = _make_assessment(db, org, user, kb_id, [ddos_id])
    try:
        calib = client.post(f"/api/assessments/{assessment.id}/calibrate", headers=_auth_headers(user))
        assert calib.status_code == 200

        _other_org, outsider = _make_org_and_user(db, "QUAN-39 test org (GET calib outsider)")
        resp = client.get(f"/api/assessments/{assessment.id}/calibration", headers=_auth_headers(outsider))
        assert resp.status_code == 403
        body = resp.json()
        assert set(body.keys()) == {"detail"}
        assert "scenarios" not in body
    finally:
        _cleanup_assessment(db, assessment.id)


@pytest.mark.parametrize("role", [Role.RISK_ANALYST, Role.CISO, Role.EXECUTIVE, Role.ADMINISTRATOR])
def test_read_calibration_all_four_roles_succeed(client, db, role):
    """QUAN-38 policy: GET /calibration is a read endpoint, allowed for
    all four roles including EXECUTIVE -- per ADR-006, hiding FAIR
    detail from an Executive view is a UI progressive-disclosure
    decision, not an API-layer gate."""
    org, calibrator = _make_org_and_user(db, f"QUAN-38 test org (GET calib {role.value} allowed)")
    _add_membership(db, calibrator, org, role=Role.RISK_ANALYST)
    kb_id = _real_kb_version_id(db)
    ddos_id = _real_risk_model_id(db, "ddos")
    assessment = _make_assessment(db, org, calibrator, kb_id, [ddos_id])
    try:
        calib = client.post(f"/api/assessments/{assessment.id}/calibrate", headers=_auth_headers(calibrator))
        assert calib.status_code == 200

        _org2, reader = _make_org_and_user(db, f"QUAN-38 test org (GET calib {role.value} reader)")
        _add_membership(db, reader, org, role=role)

        resp = client.get(f"/api/assessments/{assessment.id}/calibration", headers=_auth_headers(reader))
        assert resp.status_code == 200, resp.text
    finally:
        _cleanup_assessment(db, assessment.id)


def test_read_calibration_assessment_not_found(client, db):
    org, user = _make_org_and_user(db, "QUAN-39 test org (GET calib 404 assessment)")
    _add_membership(db, user, org)
    resp = client.get(f"/api/assessments/{uuid.uuid4()}/calibration", headers=_auth_headers(user))
    assert resp.status_code == 404


def test_read_calibration_draft_returns_404_distinct_message(client, db):
    org, user = _make_org_and_user(db, "QUAN-39 test org (GET calib draft)")
    _add_membership(db, user, org)
    kb_id = _real_kb_version_id(db)
    ddos_id = _real_risk_model_id(db, "ddos")
    assessment = _make_assessment(db, org, user, kb_id, [ddos_id], status="draft")  # never calibrated
    try:
        resp = client.get(f"/api/assessments/{assessment.id}/calibration", headers=_auth_headers(user))
        assert resp.status_code == 404
        assert resp.json()["detail"] == "No calibration exists for this assessment."
    finally:
        _cleanup_assessment(db, assessment.id)


def test_read_calibration_cascade_and_correlation(client, db):
    """Synthetic 2-scenario setup (exact control over cascade/correlation
    values), matching test_calibration_engine.py's own cascade/correlation
    copy-correctness fixture pattern."""
    org, user = _make_org_and_user(db, "QUAN-39 test org (cascade/correlation)")
    _add_membership(db, user, org)

    kb_version = KnowledgeBaseVersion(id=uuid.uuid4(), label=f"tst-{uuid.uuid4().hex[:8]}", is_current=False)
    db.add(kb_version)
    db.commit()

    def _rm(code, name, seq):
        return RiskModel(
            id=uuid.uuid4(), knowledge_base_version_id=kb_version.id, code=code, name=name, sequence_number=seq,
            baseline_tef_min=1.0, baseline_tef_ml=2.0, baseline_tef_max=3.0, baseline_vulnerability=0.5,
            baseline_primary_loss_min=1000.0, baseline_primary_loss_ml=2000.0, baseline_primary_loss_max=3000.0,
            baseline_fx_share=0.0, baseline_secondary_probability=0.0,
            baseline_secondary_loss_min=0.0, baseline_secondary_loss_ml=0.0, baseline_secondary_loss_max=0.0,
            baseline_confidence="Medium",
        )

    rm_a = _rm("synthetic_cc_trigger", "Synthetic CC Trigger", 1)
    rm_b = _rm("synthetic_cc_affected", "Synthetic CC Affected", 2)
    db.add(rm_a)
    db.add(rm_b)
    db.commit()

    db.add(CascadeRuleDefault(
        id=uuid.uuid4(), knowledge_base_version_id=kb_version.id,
        trigger_risk_model_id=rm_a.id, affected_risk_model_id=rm_b.id,
        default_uplift_min=0.3, default_uplift_max=0.3, sequence_number=1,
    ))
    db.add(CorrelationDefault(
        id=uuid.uuid4(), knowledge_base_version_id=kb_version.id,
        risk_model_a_id=rm_a.id, risk_model_b_id=rm_b.id,
        default_coefficient_min=0.2, default_coefficient_max=0.2,
    ))
    db.commit()

    assessment = _make_assessment(db, org, user, kb_version.id, [rm_a.id, rm_b.id])
    try:
        calib = client.post(f"/api/assessments/{assessment.id}/calibrate", headers=_auth_headers(user))
        assert calib.status_code == 200

        resp = client.get(f"/api/assessments/{assessment.id}/calibration", headers=_auth_headers(user))
        assert resp.status_code == 200
        body = resp.json()

        assert len(body["cascades"]) == 1
        cascade = body["cascades"][0]
        assert cascade["trigger_risk_model_code"] == "synthetic_cc_trigger"
        assert cascade["affected_risk_model_code"] == "synthetic_cc_affected"
        assert cascade["uplift"] == pytest.approx(0.3)
        assert cascade["sequence_number"] == 1
        # no contributing_rules/answer_source/basis on cascade entries at all
        assert set(cascade.keys()) == {"trigger_risk_model_code", "affected_risk_model_code", "uplift", "sequence_number"}

        assert len(body["correlations"]) == 1
        correlation = body["correlations"][0]
        assert correlation["scenario_a_code"] == "synthetic_cc_trigger"
        assert correlation["scenario_b_code"] == "synthetic_cc_affected"
        assert correlation["coefficient"] == pytest.approx(0.2)
        assert set(correlation.keys()) == {"scenario_a_code", "scenario_b_code", "coefficient"}
    finally:
        _cleanup_assessment(db, assessment.id)
        db.query(CascadeRuleDefault).filter_by(knowledge_base_version_id=kb_version.id).delete(synchronize_session=False)
        db.query(CorrelationDefault).filter_by(knowledge_base_version_id=kb_version.id).delete(synchronize_session=False)
        db.query(RiskModel).filter(RiskModel.id.in_([rm_a.id, rm_b.id])).delete(synchronize_session=False)
        db.query(KnowledgeBaseVersion).filter_by(id=kb_version.id).delete(synchronize_session=False)
        db.commit()


def test_read_calibration_reflects_recalibration(client, db):
    org, user = _make_org_and_user(db, "QUAN-39 test org (recalibration)")
    _add_membership(db, user, org)
    kb_id = _real_kb_version_id(db)
    ransomware_id = _real_risk_model_id(db, "ransomware")
    assessment = _make_assessment(db, org, user, kb_id, [ransomware_id])
    try:
        first_calib = client.post(f"/api/assessments/{assessment.id}/calibrate", headers=_auth_headers(user))
        assert first_calib.status_code == 200

        first_get = client.get(f"/api/assessments/{assessment.id}/calibration", headers=_auth_headers(user))
        first_vuln = {p["target_parameter"]: p for p in first_get.json()["scenarios"][0]["parameters"]}["vulnerability"]
        first_rule_ids = {r["fair_mapping_rule_id"] for r in first_vuln["contributing_rules"]}
        assert first_vuln["calibrated"]["value"] == pytest.approx(0.1)  # no controls answered yet

        # reject to send it back to draft (approved review-gate path), answer mfa, recalibrate
        reject = client.post(
            f"/api/assessments/{assessment.id}/reviews", headers=_auth_headers(user),
            json={"status": "rejected"},
        )
        assert reject.status_code == 200
        assert reject.json()["status"] == "draft"

        from app.assessment_models import AssessmentControlResponse
        db.add(AssessmentControlResponse(
            id=uuid.uuid4(), assessment_id=assessment.id, control_code="mfa", maturity_level="advanced",
        ))
        db.commit()

        second_calib = client.post(f"/api/assessments/{assessment.id}/calibrate", headers=_auth_headers(user))
        assert second_calib.status_code == 200

        second_get = client.get(f"/api/assessments/{assessment.id}/calibration", headers=_auth_headers(user))
        second_vuln = {p["target_parameter"]: p for p in second_get.json()["scenarios"][0]["parameters"]}["vulnerability"]
        assert second_vuln["calibrated"]["value"] == pytest.approx(0.1 * 0.02)  # mfa advanced = 0.02
        second_rule_ids = {r["fair_mapping_rule_id"] for r in second_vuln["contributing_rules"]}
        assert first_rule_ids.isdisjoint(second_rule_ids) or first_rule_ids != second_rule_ids  # genuinely new audit rows

        mfa_rule = next(r for r in second_vuln["contributing_rules"] if r["control_code"] == "mfa")
        assert mfa_rule["answer_source"] == "explicit"
    finally:
        _cleanup_assessment(db, assessment.id)


def test_read_calibration_does_not_mutate_and_never_invokes_calibrate(client, db, monkeypatch):
    org, user = _make_org_and_user(db, "QUAN-39 test org (read-only proof)")
    _add_membership(db, user, org)
    kb_id = _real_kb_version_id(db)
    ddos_id = _real_risk_model_id(db, "ddos")
    assessment = _make_assessment(db, org, user, kb_id, [ddos_id])
    try:
        calib = client.post(f"/api/assessments/{assessment.id}/calibrate", headers=_auth_headers(user))
        assert calib.status_code == 200

        scenario_count_before = db.query(CalibratedScenario).filter_by(assessment_id=assessment.id).count()
        applied_count_before = db.query(CalibrationAppliedRule).filter_by(assessment_id=assessment.id).count()
        status_before = db.query(Assessment).filter_by(id=assessment.id).one().status

        def _boom(*args, **kwargs):
            raise AssertionError("GET /calibration must never invoke calibrate_assessment")

        # Patched at the point of use inside the router module -- proves the
        # GET code path structurally never reaches this name, not just that
        # a differently-imported reference happens to be untouched.
        monkeypatch.setattr("app.routers.assessments.calibrate_assessment", _boom)

        resp = client.get(f"/api/assessments/{assessment.id}/calibration", headers=_auth_headers(user))
        assert resp.status_code == 200

        scenario_count_after = db.query(CalibratedScenario).filter_by(assessment_id=assessment.id).count()
        applied_count_after = db.query(CalibrationAppliedRule).filter_by(assessment_id=assessment.id).count()
        status_after = db.query(Assessment).filter_by(id=assessment.id).one().status

        assert scenario_count_after == scenario_count_before
        assert applied_count_after == applied_count_before
        assert status_after == status_before == "calibrated"
    finally:
        _cleanup_assessment(db, assessment.id)


def test_read_calibration_inconsistent_state_returns_generic_500(client, db):
    """Exercises the router's actual CalibrationReadError -> 500 mapping
    over real HTTP, not just calibration_reader.get_assessment_calibration
    called directly -- deliberately corrupts an otherwise-real, normally-
    calibrated assessment by deleting its CalibratedScenario rows while
    leaving status == "calibrated", then confirms the endpoint returns
    the generic message (never an internal exception string) and that
    calibration_applied_rules/status are otherwise left alone."""
    org, user = _make_org_and_user(db, "QUAN-39 test org (GET calib 500)")
    _add_membership(db, user, org)
    kb_id = _real_kb_version_id(db)
    ddos_id = _real_risk_model_id(db, "ddos")
    assessment = _make_assessment(db, org, user, kb_id, [ddos_id])
    try:
        calib = client.post(f"/api/assessments/{assessment.id}/calibrate", headers=_auth_headers(user))
        assert calib.status_code == 200

        # Deliberate corruption: remove the CalibratedScenario rows a
        # "calibrated" assessment should have, without touching status --
        # exactly the inconsistent state calibration_reader.py exists to
        # catch rather than silently treat as "never calibrated".
        db.query(CalibrationAppliedRule).filter_by(assessment_id=assessment.id).delete(synchronize_session=False)
        db.query(CalibratedScenario).filter_by(assessment_id=assessment.id).delete(synchronize_session=False)
        db.commit()

        resp = client.get(f"/api/assessments/{assessment.id}/calibration", headers=_auth_headers(user))
        assert resp.status_code == 500
        detail = resp.json()["detail"]
        assert detail == "Calibration data is inconsistent for this assessment."
        assert str(assessment.id) not in detail
        assert "CalibratedScenario" not in detail

        db.refresh(assessment)
        assert assessment.status == "calibrated"  # the corruption, not this GET, caused the state -- not further changed
    finally:
        _cleanup_assessment(db, assessment.id)
