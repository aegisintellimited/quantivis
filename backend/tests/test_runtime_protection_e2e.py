"""
E2E Integration Tests for Runtime Protection & Rate Limiting (QUAN-70).

Verifies:
1. HTTP 429 Too Many Requests with integer Retry-After on /simulate.
2. HTTP 409 Conflict when concurrent simulation is attempted for the same assessment.
3. What-If (/investment-analysis) independence from persistent simulation lock.
4. What-If rate limiting enforcement (30/min).
5. Emergency bypass toggles (RATE_LIMITING_ENABLED, SIMULATION_LOCK_ENABLED).
"""
import uuid
import pytest
from fastapi.testclient import TestClient
from sqlalchemy import event
from sqlalchemy.orm import Session

from app.assessment_models import Assessment, AssessmentRiskModelSelection
from app.config import settings
from app.core.rate_limiter import get_rate_limiter_provider
from app.core.simulation_lock import get_simulation_lock_provider
from app.database import engine, get_db
from app.knowledge_models import KnowledgeBaseVersion, RiskModel
from app.main import app
from app.models import Organisation, OrganisationMembership, Role, User
from app.security import create_access_token, hash_password

REAL_KB_LABEL = "v1.0"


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
def client(db):
    def override_get_db():
        yield db

    app.dependency_overrides[get_db] = override_get_db
    yield TestClient(app)
    app.dependency_overrides.clear()


@pytest.fixture(autouse=True)
def reset_protection_state():
    get_rate_limiter_provider().reset_for_tests()
    get_simulation_lock_provider().reset_for_tests()
    original_rl = settings.rate_limiting_enabled
    original_sl = settings.simulation_lock_enabled
    yield
    get_rate_limiter_provider().reset_for_tests()
    get_simulation_lock_provider().reset_for_tests()
    settings.rate_limiting_enabled = original_rl
    settings.simulation_lock_enabled = original_sl


def _auth_headers(user: User) -> dict[str, str]:
    token = create_access_token(subject=str(user.id))
    return {"Authorization": f"Bearer {token}"}


def _make_org_and_user(db, org_name="Protection Test Org"):
    org = Organisation(id=uuid.uuid4(), name=org_name)
    user = User(
        id=uuid.uuid4(),
        email=f"protect-{uuid.uuid4()}@example.invalid",
        hashed_password=hash_password("password"),
        full_name="Protection User",
    )
    db.add(org)
    db.add(user)
    db.commit()
    db.refresh(org)
    db.refresh(user)
    return org, user


def _add_membership(db, user, org, role=Role.RISK_ANALYST):
    mem = OrganisationMembership(
        id=uuid.uuid4(), user_id=user.id, organisation_id=org.id, role=role
    )
    db.add(mem)
    db.commit()
    return mem


def _make_approved_assessment(client, db, org, user):
    kb_id = db.query(KnowledgeBaseVersion.id).filter(KnowledgeBaseVersion.label == REAL_KB_LABEL).scalar()
    risk_model_ids = [
        row[0] for row in
        db.query(RiskModel.id).filter(RiskModel.knowledge_base_version_id == kb_id).order_by(RiskModel.sequence_number).all()
    ]
    assessment = Assessment(
        id=uuid.uuid4(),
        organisation_id=org.id,
        knowledge_base_version_id=kb_id,
        status="draft",
        created_by=user.id,
    )
    db.add(assessment)
    for rm_id in risk_model_ids:
        db.add(AssessmentRiskModelSelection(id=uuid.uuid4(), assessment_id=assessment.id, risk_model_id=rm_id))
    db.commit()
    db.refresh(assessment)

    # Calibrate & Approve
    calib = client.post(f"/api/assessments/{assessment.id}/calibrate", headers=_auth_headers(user))
    assert calib.status_code == 200, calib.text
    rev = client.post(
        f"/api/assessments/{assessment.id}/reviews",
        json={"status": "approved", "notes": "Approved for testing"},
        headers=_auth_headers(user),
    )
    assert rev.status_code == 200, rev.text
    db.refresh(assessment)
    return assessment


def test_simulate_rate_limiting_enforced_429(client, db):
    """Exceeding persistent simulation rate limit (5/min) returns HTTP 429 with Retry-After header."""
    org, user = _make_org_and_user(db)
    _add_membership(db, user, org)
    assessment = _make_approved_assessment(client, db, org, user)

    # User limit is 5/min
    for i in range(5):
        resp = client.post(f"/api/assessments/{assessment.id}/simulate", headers=_auth_headers(user))
        assert resp.status_code == 200, f"Request {i+1} failed: {resp.text}"

    # 6th request rejected
    resp_429 = client.post(f"/api/assessments/{assessment.id}/simulate", headers=_auth_headers(user))
    assert resp_429.status_code == 429
    assert "Rate limit exceeded" in resp_429.text
    assert "Retry-After" in resp_429.headers
    assert int(resp_429.headers["Retry-After"]) >= 1


def test_simulate_assessment_locking_409(client, db):
    """When assessment simulation lock is active, concurrent simulation returns HTTP 409 Conflict."""
    org, user = _make_org_and_user(db)
    _add_membership(db, user, org)
    assessment = _make_approved_assessment(client, db, org, user)

    # Manually hold lock
    lock_provider = get_simulation_lock_provider()
    res = lock_provider.acquire_lock(assessment.id)
    assert res.acquired is True

    try:
        resp = client.post(f"/api/assessments/{assessment.id}/simulate", headers=_auth_headers(user))
        assert resp.status_code == 409
        assert "already in progress" in resp.text
    finally:
        lock_provider.release_lock(assessment.id, res.token)


def test_whatif_rate_limiting_independent_of_persistent_lock(client, db):
    """What-If executes successfully even if persistent simulation lock is held, but enforces 30/min limit."""
    org, user = _make_org_and_user(db)
    _add_membership(db, user, org)
    assessment = _make_approved_assessment(client, db, org, user)

    # Acquire persistent lock on assessment
    lock_provider = get_simulation_lock_provider()
    lock_res = lock_provider.acquire_lock(assessment.id)
    assert lock_res.acquired is True

    try:
        # What-If payload
        payload = {
            "proposed_controls": [
                {
                    "control_code": "waf",
                    "proposed_maturity_level": "advanced",
                    "include_capex": True,
                    "capex_amount": 10000.0,
                    "amortisation_years": 1,
                    "include_opex": False,
                    "currency": "NGN",
                    "source_type": "CUSTOMER_OVERRIDE",
                }
            ],
            "reporting_currency": "NGN",
            "trials": 500,
        }

        # Set whatif user limit to 2 for fast test execution
        settings.rate_limit_whatif_user = 2

        # Request 1: What-If succeeds despite persistent lock!
        resp1 = client.post(
            f"/api/assessments/{assessment.id}/investment-analysis",
            json=payload,
            headers=_auth_headers(user),
        )
        assert resp1.status_code == 200, resp1.text

        # Request 2: Still within limit
        resp2 = client.post(
            f"/api/assessments/{assessment.id}/investment-analysis",
            json=payload,
            headers=_auth_headers(user),
        )
        assert resp2.status_code == 200, resp2.text

        # Request 3: Reached limit -> 429
        resp3 = client.post(
            f"/api/assessments/{assessment.id}/investment-analysis",
            json=payload,
            headers=_auth_headers(user),
        )
        assert resp3.status_code == 429
        assert "Rate limit exceeded" in resp3.text
        assert "Retry-After" in resp3.headers
    finally:
        lock_provider.release_lock(assessment.id, lock_res.token)


def test_runtime_protection_emergency_bypass(client, db):
    """Emergency toggles bypass rate limiting and locking with observable log warnings."""
    org, user = _make_org_and_user(db)
    _add_membership(db, user, org)
    assessment = _make_approved_assessment(client, db, org, user)

    # Disable rate limiting
    settings.rate_limiting_enabled = False

    # Dispatch 7 requests (would normally fail at 6th)
    for _ in range(6):
        resp = client.post(f"/api/assessments/{assessment.id}/simulate", headers=_auth_headers(user))
        assert resp.status_code == 200

    # Also test lock bypass
    settings.simulation_lock_enabled = False
    lock_provider = get_simulation_lock_provider()
    lock_res = lock_provider.acquire_lock(assessment.id)
    assert lock_res.acquired is True

    try:
        # With lock disabled, simulate succeeds despite active in-memory lock
        resp = client.post(f"/api/assessments/{assessment.id}/simulate", headers=_auth_headers(user))
        assert resp.status_code == 200
    finally:
        lock_provider.release_lock(assessment.id, lock_res.token)
