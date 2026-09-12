"""
QUAN-15 Phase 3: tests for POST /api/assessments/{id}/simulate and
GET /api/assessments/{id}/simulations/latest.

TestClient-based, matching test_assessments.py's exact pattern -- real
JWTs, the real outer-transaction/savepoint-wrapped Postgres session via
get_db override, no mocked dependency. This is the actual HTTP layer
(Phase 3, unlike Phases 1-2's direct-function-call tests), so it's
tested as HTTP, per QUAN-14's original integration-test discipline.
"""
from __future__ import annotations

import uuid

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import event
from sqlalchemy.orm import Session

from app.assessment_models import Assessment, AssessmentRiskModelSelection
from app.database import engine, get_db
from app.knowledge_models import KnowledgeBaseVersion, RiskModel
from app.main import app
from app.models import Organisation, OrganisationMembership, Role, User
from app.security import create_access_token, hash_password
from app.simulation_models import SimulationRun, SimulationScenarioResult

REAL_KB_LABEL = "v1.0"


@pytest.fixture()
def db():
    """Same outer-transaction/savepoint pattern as
    test_assessments.py's `db` fixture -- always rolled back at
    teardown."""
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
        id=uuid.uuid4(), email=f"simulate-test-{uuid.uuid4()}@example.invalid",
        hashed_password=hash_password("irrelevant-not-testing-login"), full_name="Simulate Endpoint Test User",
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


def _all_real_risk_model_ids(db, kb_id):
    return [
        row[0] for row in
        db.query(RiskModel.id).filter(RiskModel.knowledge_base_version_id == kb_id).order_by(RiskModel.sequence_number).all()
    ]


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


def _make_approved_assessment(client, db, org, user, kb_id, risk_model_ids):
    """Real HTTP through /calibrate and /reviews -- matching
    test_assessments.py's own established pattern for these two steps."""
    assessment = _make_assessment(db, org, user, kb_id, risk_model_ids)

    calib_resp = client.post(f"/api/assessments/{assessment.id}/calibrate", headers=_auth_headers(user))
    assert calib_resp.status_code == 200, calib_resp.text

    review_resp = client.post(
        f"/api/assessments/{assessment.id}/reviews",
        json={"status": "approved", "notes": None},
        headers=_auth_headers(user),
    )
    assert review_resp.status_code == 200, review_resp.text

    return assessment


# --- POST /simulate ---------------------------------------------------------

def test_simulate_member_succeeds_and_persists(client, db):
    org, user = _make_org_and_user(db, "QUAN-15 Phase 3 simulate test org")
    _add_membership(db, user, org)
    kb_id = _real_kb_version_id(db)
    risk_model_ids = _all_real_risk_model_ids(db, kb_id)
    assessment = _make_approved_assessment(client, db, org, user, kb_id, risk_model_ids)

    resp = client.post(f"/api/assessments/{assessment.id}/simulate", headers=_auth_headers(user))
    assert resp.status_code == 200, resp.text
    body = resp.json()

    assert body["assessment_id"] == str(assessment.id)
    assert body["status"] == "completed"
    assert body["trials"] == 10000
    assert body["seed"] == 42
    assert len(body["scenario_results"]) == 8
    assert body["engine_version"] == "0.1.0"
    assert body["input_state_fingerprint"] is not None
    assert len(body["input_state_fingerprint"]) == 64
    assert body["contract_version"] == "1.0.0"
    assert body["git_commit_sha"] is not None

    persisted_run = db.get(SimulationRun, uuid.UUID(body["id"]))
    assert persisted_run is not None
    assert persisted_run.assessment_id == assessment.id
    assert persisted_run.engine_version == "0.1.0"
    assert persisted_run.input_state_fingerprint == body["input_state_fingerprint"]
    assert persisted_run.contract_version == "1.0.0"
    assert persisted_run.git_commit_sha == body["git_commit_sha"]

    persisted_results = (
        db.query(SimulationScenarioResult)
        .filter(SimulationScenarioResult.simulation_run_id == persisted_run.id)
        .all()
    )
    assert len(persisted_results) == 8


def test_simulate_non_approved_returns_409_no_side_effects(client, db):
    org, user = _make_org_and_user(db, "QUAN-15 Phase 3 non-approved test org")
    _add_membership(db, user, org)
    kb_id = _real_kb_version_id(db)
    risk_model_ids = _all_real_risk_model_ids(db, kb_id)
    # draft -- never calibrated or approved
    assessment = _make_assessment(db, org, user, kb_id, risk_model_ids)

    resp = client.post(f"/api/assessments/{assessment.id}/simulate", headers=_auth_headers(user))
    assert resp.status_code == 409, resp.text
    assert "draft" in resp.json()["detail"]

    assert db.query(SimulationRun).filter(SimulationRun.assessment_id == assessment.id).count() == 0


def test_simulate_non_member_forbidden_no_side_effects(client, db):
    org, user = _make_org_and_user(db, "QUAN-15 Phase 3 owner org")
    _add_membership(db, user, org)
    outsider_org, outsider = _make_org_and_user(db, "QUAN-15 Phase 3 outsider org")
    kb_id = _real_kb_version_id(db)
    risk_model_ids = _all_real_risk_model_ids(db, kb_id)
    assessment = _make_approved_assessment(client, db, org, user, kb_id, risk_model_ids)

    resp = client.post(f"/api/assessments/{assessment.id}/simulate", headers=_auth_headers(outsider))
    assert resp.status_code == 403, resp.text

    assert db.query(SimulationRun).filter(SimulationRun.assessment_id == assessment.id).count() == 0


# --- POST /simulate -- QUAN-38 role authorization --------------------------

def test_simulate_executive_role_forbidden_no_side_effects(client, db):
    """QUAN-38 policy: simulate is a mutating/operator action -- EXECUTIVE
    is a read/consumer role and must not be able to trigger it."""
    org, operator = _make_org_and_user(db, "QUAN-38 test org (simulate setup operator)")
    _add_membership(db, operator, org, role=Role.RISK_ANALYST)
    kb_id = _real_kb_version_id(db)
    risk_model_ids = _all_real_risk_model_ids(db, kb_id)
    assessment = _make_approved_assessment(client, db, org, operator, kb_id, risk_model_ids)

    _throwaway_org, executive = _make_org_and_user(db, "QUAN-38 test org (simulate executive forbidden)")
    _add_membership(db, executive, org, role=Role.EXECUTIVE)

    resp = client.post(f"/api/assessments/{assessment.id}/simulate", headers=_auth_headers(executive))
    assert resp.status_code == 403, resp.text
    body = resp.json()
    assert body == {"detail": "You do not have permission to perform this action."}
    assert "executive" not in str(body).lower()

    assert db.query(SimulationRun).filter(SimulationRun.assessment_id == assessment.id).count() == 0


def test_simulate_ciso_role_succeeds(client, db):
    """QUAN-38 policy: CISO is an allowed operator role for simulate."""
    org, operator = _make_org_and_user(db, "QUAN-38 test org (simulate setup operator 2)")
    _add_membership(db, operator, org, role=Role.RISK_ANALYST)
    kb_id = _real_kb_version_id(db)
    risk_model_ids = _all_real_risk_model_ids(db, kb_id)
    assessment = _make_approved_assessment(client, db, org, operator, kb_id, risk_model_ids)

    _throwaway_org, ciso = _make_org_and_user(db, "QUAN-38 test org (simulate ciso allowed)")
    _add_membership(db, ciso, org, role=Role.CISO)

    resp = client.post(f"/api/assessments/{assessment.id}/simulate", headers=_auth_headers(ciso))
    assert resp.status_code == 200, resp.text
    assert db.query(SimulationRun).filter(SimulationRun.assessment_id == assessment.id).count() == 1


def test_simulate_not_found_returns_404(client, db):
    org, user = _make_org_and_user(db, "QUAN-15 Phase 3 not-found test org")
    _add_membership(db, user, org)

    resp = client.post(f"/api/assessments/{uuid.uuid4()}/simulate", headers=_auth_headers(user))
    assert resp.status_code == 404, resp.text


# --- GET /simulations/latest -------------------------------------------------

def test_read_latest_simulation_matches_what_post_just_created(client, db):
    org, user = _make_org_and_user(db, "QUAN-15 Phase 3 read-back test org")
    _add_membership(db, user, org)
    kb_id = _real_kb_version_id(db)
    risk_model_ids = _all_real_risk_model_ids(db, kb_id)
    assessment = _make_approved_assessment(client, db, org, user, kb_id, risk_model_ids)

    post_resp = client.post(f"/api/assessments/{assessment.id}/simulate", headers=_auth_headers(user))
    assert post_resp.status_code == 200, post_resp.text
    posted = post_resp.json()

    get_resp = client.get(f"/api/assessments/{assessment.id}/simulations/latest", headers=_auth_headers(user))
    assert get_resp.status_code == 200, get_resp.text
    fetched = get_resp.json()

    assert fetched["id"] == posted["id"]
    assert fetched["eal_mean"] == posted["eal_mean"]
    assert fetched["eal_median"] == posted["eal_median"]
    assert fetched["p95"] == posted["p95"]
    assert fetched["p99"] == posted["p99"]
    assert fetched["baseline_eal_mean"] == posted["baseline_eal_mean"]
    assert fetched["baseline_eal_median"] == posted["baseline_eal_median"]
    assert fetched["baseline_p95"] == posted["baseline_p95"]
    assert fetched["baseline_p99"] == posted["baseline_p99"]
    assert fetched["realised_reduction_eal_mean"] == posted["realised_reduction_eal_mean"]
    assert fetched["realised_reduction_p95"] == posted["realised_reduction_p95"]
    assert fetched["realised_reduction_p99"] == posted["realised_reduction_p99"]
    assert fetched["scenario_results"] == posted["scenario_results"]

    # QUAN-53: Verify baseline and reduction fields are non-null floats
    assert posted["baseline_eal_mean"] is not None
    assert posted["realised_reduction_eal_mean"] is not None
    for s in posted["scenario_results"]:
        assert s["baseline_mean"] is not None
        assert s["realised_reduction_mean"] is not None


@pytest.mark.parametrize("role", [Role.RISK_ANALYST, Role.CISO, Role.EXECUTIVE, Role.ADMINISTRATOR])
def test_read_latest_simulation_all_four_roles_succeed(client, db, role):
    """QUAN-38 policy: GET /simulations/latest is a read endpoint, allowed
    for all four roles including EXECUTIVE -- the headline loss numbers
    are the most executive-relevant output in the system."""
    org, operator = _make_org_and_user(db, f"QUAN-38 test org (GET sim {role.value} setup operator)")
    _add_membership(db, operator, org, role=Role.RISK_ANALYST)
    kb_id = _real_kb_version_id(db)
    risk_model_ids = _all_real_risk_model_ids(db, kb_id)
    assessment = _make_approved_assessment(client, db, org, operator, kb_id, risk_model_ids)

    post_resp = client.post(f"/api/assessments/{assessment.id}/simulate", headers=_auth_headers(operator))
    assert post_resp.status_code == 200, post_resp.text

    _throwaway_org, reader = _make_org_and_user(db, f"QUAN-38 test org (GET sim {role.value} reader)")
    _add_membership(db, reader, org, role=role)

    resp = client.get(f"/api/assessments/{assessment.id}/simulations/latest", headers=_auth_headers(reader))
    assert resp.status_code == 200, resp.text


def test_read_latest_simulation_returns_second_run_after_rerun(client, db):
    org, user = _make_org_and_user(db, "QUAN-15 Phase 3 rerun test org")
    _add_membership(db, user, org)
    kb_id = _real_kb_version_id(db)
    risk_model_ids = _all_real_risk_model_ids(db, kb_id)
    assessment = _make_approved_assessment(client, db, org, user, kb_id, risk_model_ids)

    first_resp = client.post(f"/api/assessments/{assessment.id}/simulate", headers=_auth_headers(user))
    assert first_resp.status_code == 200, first_resp.text
    first_id = first_resp.json()["id"]

    second_resp = client.post(f"/api/assessments/{assessment.id}/simulate", headers=_auth_headers(user))
    assert second_resp.status_code == 200, second_resp.text
    second_id = second_resp.json()["id"]

    assert second_id != first_id

    get_resp = client.get(f"/api/assessments/{assessment.id}/simulations/latest", headers=_auth_headers(user))
    assert get_resp.status_code == 200, get_resp.text
    assert get_resp.json()["id"] == second_id

    assert db.query(SimulationRun).filter(SimulationRun.assessment_id == assessment.id).count() == 2


def test_read_latest_simulation_no_runs_returns_404(client, db):
    org, user = _make_org_and_user(db, "QUAN-15 Phase 3 no-runs test org")
    _add_membership(db, user, org)
    kb_id = _real_kb_version_id(db)
    risk_model_ids = _all_real_risk_model_ids(db, kb_id)
    assessment = _make_approved_assessment(client, db, org, user, kb_id, risk_model_ids)

    resp = client.get(f"/api/assessments/{assessment.id}/simulations/latest", headers=_auth_headers(user))
    assert resp.status_code == 404, resp.text


def test_read_latest_simulation_not_found_returns_404(client, db):
    org, user = _make_org_and_user(db, "QUAN-15 Phase 3 read not-found test org")
    _add_membership(db, user, org)

    resp = client.get(f"/api/assessments/{uuid.uuid4()}/simulations/latest", headers=_auth_headers(user))
    assert resp.status_code == 404, resp.text
