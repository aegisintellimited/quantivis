"""
Comprehensive integration tests for QUAN-56 Control Contribution API routes (Slice 2).

Tests the real HTTP/API endpoints:
- GET /api/assessments/{assessment_id}/control-contribution
- GET /api/v1/assessments/{assessment_id}/control-contribution (v1 alias)

Covers:
1. Basic success case with active and unimplemented controls
2. V1 route alias equivalence
3. Authentication & RBAC (Anonymous 401, RISK_ANALYST, CISO, EXECUTIVE, ADMINISTRATOR 200)
4. Tenant isolation (cross-tenant 403)
5. No-simulation case (HTTP 200, has_simulation=False, attribution_status="no_simulation")
6. Pre-QUAN-53 unpopulated baseline case (baseline_eal_mean=None)
7. Zero active controls (attribution_status="no_active_controls")
8. Zero programme reduction (ΔEAL == 0)
9. Negative programme reduction (ΔEAL < 0)
10. Negative control marginal handling (preservation in M_raw, 0 in M_eligible, "negative" status)
11. Positive marginal allocation & mathematical allocation identity (I_prog + sum(M_eligible) == ΔEAL)
12. Domain aggregation (grouping by Control.category, share aggregation, fallback category)
13. Unimplemented controls representation
14. LRU cache repeat request performance & cache hits
15. LRU cache invalidation via new SimulationRun UUID
16. Terminology guardrails (asserting absence of prohibited words in API payload)
17. Error handling (nonexistent UUID 404, invalid UUID 422)
"""
from __future__ import annotations

import uuid
from datetime import datetime, timezone
from decimal import Decimal

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import event
from sqlalchemy.orm import Session

from app.assessment_models import (
    Assessment,
    AssessmentControlResponse,
    AssessmentRiskModelSelection,
)
from app.calibration_engine import calibrate_assessment
from app.control_contribution import (
    clear_control_contribution_cache,
    get_control_contribution_cache_info,
)
from app.database import engine, get_db
from app.knowledge_models import KnowledgeBaseVersion, RiskModel
from app.main import app
from app.models import Organisation, OrganisationMembership, Role, User
from app.review_gate import submit_review
from app.security import create_access_token, hash_password
from app.simulation_engine import run_and_persist_simulation
from app.simulation_models import SimulationRun

REAL_KB_LABEL = "v1.0"


# =========================================================================
# Test Fixtures & Database Transaction Rollback
# =========================================================================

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
def reset_cache():
    """Ensure in-memory LRU cache is clean before and after every test."""
    clear_control_contribution_cache()
    yield
    clear_control_contribution_cache()


def _make_user_with_role(db: Session, org: Organisation, role: Role) -> tuple[User, str]:
    user = User(
        id=uuid.uuid4(),
        email=f"cc-test-{uuid.uuid4()}@example.invalid",
        hashed_password=hash_password("irrelevant-password"),
        full_name=f"Test User {role.value}",
    )
    membership = OrganisationMembership(
        id=uuid.uuid4(),
        user_id=user.id,
        organisation_id=org.id,
        role=role,
    )
    db.add_all([user, membership])
    db.commit()
    token = create_access_token(subject=str(user.id))
    return user, token


def _make_assessment_with_pipeline(
    db: Session,
    org: Organisation,
    user: User,
    control_responses: dict[str, str] | None = None,
    simulate: bool = True,
) -> tuple[Assessment, SimulationRun | None]:
    kb = db.query(KnowledgeBaseVersion).filter(KnowledgeBaseVersion.label == REAL_KB_LABEL).one()
    risk_models = (
        db.query(RiskModel)
        .filter(RiskModel.knowledge_base_version_id == kb.id)
        .order_by(RiskModel.sequence_number)
        .all()
    )

    assessment = Assessment(
        id=uuid.uuid4(),
        organisation_id=org.id,
        knowledge_base_version_id=kb.id,
        status="draft",
        created_by=user.id,
    )
    db.add(assessment)

    for rm in risk_models:
        db.add(AssessmentRiskModelSelection(id=uuid.uuid4(), assessment_id=assessment.id, risk_model_id=rm.id))

    for code, maturity in (control_responses or {}).items():
        db.add(AssessmentControlResponse(
            id=uuid.uuid4(),
            assessment_id=assessment.id,
            control_code=code,
            maturity_level=maturity,
        ))

    db.commit()
    db.refresh(assessment)

    calibrate_assessment(db, assessment)
    submit_review(db, assessment, reviewer=user, status="approved", notes=None)

    sim_run: SimulationRun | None = None
    if simulate:
        sim_run = run_and_persist_simulation(db, assessment.id)

    return assessment, sim_run


def _seed_custom_simulation_run(
    db: Session,
    assessment: Assessment,
    baseline_eal: float | None = 100_000_000.0,
    residual_eal: float | None = 40_000_000.0,
) -> SimulationRun:
    run = SimulationRun(
        id=uuid.uuid4(),
        assessment_id=assessment.id,
        status="completed",
        trials=10000,
        seed=42,
        correlated=True,
        knowledge_base_version_id=assessment.knowledge_base_version_id,
        started_at=datetime.now(timezone.utc),
        completed_at=datetime.now(timezone.utc),
        eal_mean=Decimal(str(residual_eal)) if residual_eal is not None else None,
        eal_median=Decimal(str(residual_eal * 0.9)) if residual_eal is not None else None,
        p95=Decimal("150000000.0"),
        p99=Decimal("200000000.0"),
        baseline_eal_mean=Decimal(str(baseline_eal)) if baseline_eal is not None else None,
        baseline_eal_median=Decimal(str(baseline_eal * 0.9)) if baseline_eal is not None else None,
        baseline_p95=Decimal("250000000.0"),
        baseline_p99=Decimal("300000000.0"),
    )
    db.add(run)
    db.commit()
    return run


# =========================================================================
# Tests
# =========================================================================

def test_basic_success_case(client, db):
    """Section 8: Basic success case with active and unimplemented controls."""
    org = Organisation(id=uuid.uuid4(), name="CC Org Success")
    db.add(org)
    db.commit()
    user, token = _make_user_with_role(db, org, Role.RISK_ANALYST)

    # Active controls: mfa: intermediate, edr: basic
    assessment, sim_run = _make_assessment_with_pipeline(
        db, org, user,
        control_responses={"mfa": "intermediate", "edr": "basic"},
        simulate=True,
    )

    resp = client.get(
        f"/api/assessments/{assessment.id}/control-contribution",
        headers={"Authorization": f"Bearer {token}"},
    )
    assert resp.status_code == 200
    data = resp.json()

    assert data["assessment_id"] == str(assessment.id)
    assert data["has_simulation"] is True
    assert data["simulation_run_id"] == str(sim_run.id)
    assert data["reporting_currency"] == "NGN"
    assert data["attribution_status"] == "available"
    assert data["attribution_reason"] is None
    assert data["programme_delta_eal"] > 0
    assert data["sum_eligible_marginal_contributions"] > 0
    assert data["sum_raw_marginal_contributions"] > 0
    assert data["unallocated_programme_interaction_effect"] is not None
    assert data["unallocated_programme_interaction_share"] is not None

    # Verify domains returned
    assert len(data["domains"]) > 0
    domain_names = [d["name"] for d in data["domains"]]
    assert "Identity & Access" in domain_names
    assert "Detection & Response" in domain_names

    # Verify controls returned (all 10 KB controls represented)
    assert len(data["controls"]) == 10
    active_items = [c for c in data["controls"] if c["marginal_status"] != "unimplemented"]
    unimplemented_items = [c for c in data["controls"] if c["marginal_status"] == "unimplemented"]
    assert len(active_items) == 2
    assert len(unimplemented_items) == 8

    # Verify active control attributes
    mfa_item = next(c for c in active_items if c["control_code"] == "mfa")
    assert mfa_item["category"] == "Identity & Access"
    assert mfa_item["maturity_level"] == "intermediate"
    assert mfa_item["target_parameter"] == "vulnerability"
    assert mfa_item["raw_marginal_contribution"] > 0
    assert mfa_item["eligible_marginal_contribution"] > 0
    assert mfa_item["relative_contribution_share"] > 0
    assert mfa_item["marginal_status"] == "positive"


def test_v1_route_alias(client, db):
    """Section 9: Verify GET /api/v1/... produces identical payload to /api/..."""
    org = Organisation(id=uuid.uuid4(), name="CC Org V1")
    db.add(org)
    db.commit()
    user, token = _make_user_with_role(db, org, Role.CISO)

    assessment, _ = _make_assessment_with_pipeline(
        db, org, user,
        control_responses={"mfa": "advanced"},
        simulate=True,
    )

    resp_std = client.get(
        f"/api/assessments/{assessment.id}/control-contribution",
        headers={"Authorization": f"Bearer {token}"},
    )
    resp_v1 = client.get(
        f"/api/v1/assessments/{assessment.id}/control-contribution",
        headers={"Authorization": f"Bearer {token}"},
    )

    assert resp_std.status_code == 200
    assert resp_v1.status_code == 200
    assert resp_std.json() == resp_v1.json()


def test_authentication_and_roles(client, db):
    """Section 10: Auth verification (anonymous 401, all 4 roles 200)."""
    org = Organisation(id=uuid.uuid4(), name="CC Org Auth")
    db.add(org)
    db.commit()

    admin_user, admin_token = _make_user_with_role(db, org, Role.ADMINISTRATOR)
    assessment, _ = _make_assessment_with_pipeline(
        db, org, admin_user,
        control_responses={"mfa": "basic"},
        simulate=True,
    )

    # 1. Anonymous -> 401
    resp_anon = client.get(f"/api/assessments/{assessment.id}/control-contribution")
    assert resp_anon.status_code == 401

    # 2. RISK_ANALYST -> 200
    _, ra_token = _make_user_with_role(db, org, Role.RISK_ANALYST)
    resp_ra = client.get(
        f"/api/assessments/{assessment.id}/control-contribution",
        headers={"Authorization": f"Bearer {ra_token}"},
    )
    assert resp_ra.status_code == 200

    # 3. CISO -> 200
    _, ciso_token = _make_user_with_role(db, org, Role.CISO)
    resp_ciso = client.get(
        f"/api/assessments/{assessment.id}/control-contribution",
        headers={"Authorization": f"Bearer {ciso_token}"},
    )
    assert resp_ciso.status_code == 200

    # 4. EXECUTIVE -> 200
    _, exec_token = _make_user_with_role(db, org, Role.EXECUTIVE)
    resp_exec = client.get(
        f"/api/assessments/{assessment.id}/control-contribution",
        headers={"Authorization": f"Bearer {exec_token}"},
    )
    assert resp_exec.status_code == 200

    # 5. ADMINISTRATOR -> 200
    resp_admin = client.get(
        f"/api/assessments/{assessment.id}/control-contribution",
        headers={"Authorization": f"Bearer {admin_token}"},
    )
    assert resp_admin.status_code == 200


def test_tenant_isolation(client, db):
    """Section 11: Cross-tenant isolation (user in Org B cannot access Org A)."""
    org_a = Organisation(id=uuid.uuid4(), name="Org A")
    org_b = Organisation(id=uuid.uuid4(), name="Org B")
    db.add_all([org_a, org_b])
    db.commit()

    user_a, _ = _make_user_with_role(db, org_a, Role.RISK_ANALYST)
    _, token_b = _make_user_with_role(db, org_b, Role.RISK_ANALYST)

    assessment_a, _ = _make_assessment_with_pipeline(
        db, org_a, user_a,
        control_responses={"mfa": "basic"},
        simulate=True,
    )

    # User B requests Assessment A -> 403
    resp = client.get(
        f"/api/assessments/{assessment_a.id}/control-contribution",
        headers={"Authorization": f"Bearer {token_b}"},
    )
    assert resp.status_code == 403
    assert "Not a member" in resp.json()["detail"]


def test_no_simulation_case(client, db):
    """Section 12: Assessment with no simulation run returns fast with has_simulation=False."""
    org = Organisation(id=uuid.uuid4(), name="CC Org No Sim")
    db.add(org)
    db.commit()
    user, token = _make_user_with_role(db, org, Role.RISK_ANALYST)

    assessment, _ = _make_assessment_with_pipeline(
        db, org, user,
        control_responses={"mfa": "basic"},
        simulate=False,  # Unsimulated
    )

    resp = client.get(
        f"/api/assessments/{assessment.id}/control-contribution",
        headers={"Authorization": f"Bearer {token}"},
    )
    assert resp.status_code == 200
    data = resp.json()
    assert data["has_simulation"] is False
    assert data["simulation_run_id"] is None
    assert data["attribution_status"] == "no_simulation"
    assert data["programme_delta_eal"] is None
    assert data["domains"] == []
    assert data["controls"] == []


def test_pre_quan_53_unpopulated_baseline(client, db):
    """Section 13: SimulationRun with baseline_eal_mean = None."""
    org = Organisation(id=uuid.uuid4(), name="CC Org Pre-53")
    db.add(org)
    db.commit()
    user, token = _make_user_with_role(db, org, Role.RISK_ANALYST)

    assessment, _ = _make_assessment_with_pipeline(
        db, org, user,
        control_responses={"mfa": "basic"},
        simulate=False,
    )
    # Seed simulation run without baseline metrics
    _seed_custom_simulation_run(db, assessment, baseline_eal=None, residual_eal=50_000_000.0)

    resp = client.get(
        f"/api/assessments/{assessment.id}/control-contribution",
        headers={"Authorization": f"Bearer {token}"},
    )
    assert resp.status_code == 200
    data = resp.json()
    assert data["has_simulation"] is True
    assert data["attribution_status"] == "no_simulation"
    assert "Baseline exposure is not populated" in data["attribution_reason"]
    assert data["programme_delta_eal"] is None


def test_zero_active_controls(client, db):
    """Section 14: All controls not_implemented produces attribution_status='no_active_controls'."""
    org = Organisation(id=uuid.uuid4(), name="CC Org Zero Active")
    db.add(org)
    db.commit()
    user, token = _make_user_with_role(db, org, Role.RISK_ANALYST)

    # Empty responses -> defaults to not_implemented
    assessment, sim_run = _make_assessment_with_pipeline(
        db, org, user,
        control_responses={},
        simulate=True,
    )

    resp = client.get(
        f"/api/assessments/{assessment.id}/control-contribution",
        headers={"Authorization": f"Bearer {token}"},
    )
    assert resp.status_code == 200
    data = resp.json()
    assert data["has_simulation"] is True
    assert data["attribution_status"] == "no_active_controls"
    assert data["sum_eligible_marginal_contributions"] == 0.0
    assert data["unallocated_programme_interaction_effect"] is None
    # All controls listed as unimplemented
    for c in data["controls"]:
        assert c["marginal_status"] == "unimplemented"


def test_zero_programme_reduction(client, db):
    """Section 15: ΔEAL == 0 produces attribution_status='zero_programme_reduction'."""
    org = Organisation(id=uuid.uuid4(), name="CC Org Zero Red")
    db.add(org)
    db.commit()
    user, token = _make_user_with_role(db, org, Role.RISK_ANALYST)

    assessment, _ = _make_assessment_with_pipeline(
        db, org, user,
        control_responses={"mfa": "basic"},
        simulate=False,
    )
    # Seed run where baseline == residual (ΔEAL = 0)
    _seed_custom_simulation_run(db, assessment, baseline_eal=50_000_000.0, residual_eal=50_000_000.0)

    resp = client.get(
        f"/api/assessments/{assessment.id}/control-contribution",
        headers={"Authorization": f"Bearer {token}"},
    )
    assert resp.status_code == 200
    data = resp.json()
    assert data["attribution_status"] == "zero_programme_reduction"
    assert data["programme_delta_eal"] == 0.0
    assert data["unallocated_programme_interaction_effect"] is None
    assert data["unallocated_programme_interaction_share"] is None
    for c in data["controls"]:
        assert c["relative_contribution_share"] is None


def test_negative_programme_reduction(client, db):
    """Section 16: ΔEAL < 0 produces attribution_status='negative_programme_reduction'."""
    org = Organisation(id=uuid.uuid4(), name="CC Org Neg Red")
    db.add(org)
    db.commit()
    user, token = _make_user_with_role(db, org, Role.RISK_ANALYST)

    assessment, _ = _make_assessment_with_pipeline(
        db, org, user,
        control_responses={"mfa": "basic"},
        simulate=False,
    )
    # Residual (60M) exceeds baseline (40M) -> ΔEAL = -20M
    _seed_custom_simulation_run(db, assessment, baseline_eal=40_000_000.0, residual_eal=60_000_000.0)

    resp = client.get(
        f"/api/assessments/{assessment.id}/control-contribution",
        headers={"Authorization": f"Bearer {token}"},
    )
    assert resp.status_code == 200
    data = resp.json()
    assert data["attribution_status"] == "negative_programme_reduction"
    assert data["programme_delta_eal"] == -20_000_000.0
    assert data["unallocated_programme_interaction_effect"] is None
    assert data["unallocated_programme_interaction_share"] is None


def test_negative_control_marginal_handling(client, db, monkeypatch):
    """Section 17: Case D - Negative raw marginal is preserved in raw, clamped to 0 in eligible, relative share is 0."""
    org = Organisation(id=uuid.uuid4(), name="CC Org Neg Marginal")
    db.add(org)
    db.commit()
    user, token = _make_user_with_role(db, org, Role.RISK_ANALYST)

    assessment, _ = _make_assessment_with_pipeline(
        db, org, user,
        control_responses={"mfa": "intermediate", "edr": "intermediate"},
        simulate=True,
    )

    def mock_loo(*args, **kwargs):
        return {"mfa": -5_000.0, "edr": 35_000.0}

    import app.control_contribution as cc
    monkeypatch.setattr(cc, "_cached_execute_loo_simulations", mock_loo)

    resp = client.get(
        f"/api/assessments/{assessment.id}/control-contribution",
        headers={"Authorization": f"Bearer {token}"},
    )
    assert resp.status_code == 200
    data = resp.json()

    assert data["attribution_status"] == "available"
    assert data["sum_eligible_marginal_contributions"] == 35_000.0
    assert data["sum_raw_marginal_contributions"] == 30_000.0

    mfa_item = next(c for c in data["controls"] if c["control_code"] == "mfa")
    assert mfa_item["raw_marginal_contribution"] == -5_000.0
    assert mfa_item["eligible_marginal_contribution"] == 0.0
    assert mfa_item["relative_contribution_share"] == 0.0
    assert mfa_item["marginal_status"] == "negative"

    edr_item = next(c for c in data["controls"] if c["control_code"] == "edr")
    assert edr_item["raw_marginal_contribution"] == 35_000.0
    assert edr_item["eligible_marginal_contribution"] == 35_000.0
    assert edr_item["relative_contribution_share"] == 1.0
    assert edr_item["marginal_status"] == "positive"


def test_positive_marginal_allocation_and_identity(client, db):
    """Section 18 & 19: Relative share sums to 100% and mathematical identity I_prog + sum(M_eligible) == ΔEAL."""
    org = Organisation(id=uuid.uuid4(), name="CC Org Identity")
    db.add(org)
    db.commit()
    user, token = _make_user_with_role(db, org, Role.RISK_ANALYST)

    # Active controls across different domains
    assessment, _ = _make_assessment_with_pipeline(
        db, org, user,
        control_responses={"mfa": "intermediate", "edr": "intermediate"},
        simulate=True,
    )

    resp = client.get(
        f"/api/assessments/{assessment.id}/control-contribution",
        headers={"Authorization": f"Bearer {token}"},
    )
    assert resp.status_code == 200
    data = resp.json()

    assert data["attribution_status"] == "available"
    delta_eal = data["programme_delta_eal"]
    sum_eligible = data["sum_eligible_marginal_contributions"]
    i_prog = data["unallocated_programme_interaction_effect"]
    s_prog = data["unallocated_programme_interaction_share"]

    # Mathematical allocation identity
    assert (sum_eligible + i_prog) == pytest.approx(delta_eal, abs=1e-3)
    assert s_prog == pytest.approx(i_prog / delta_eal, abs=1e-6)

    # Relative contribution shares of active controls sum to 100%
    active_controls = [c for c in data["controls"] if c["marginal_status"] != "unimplemented"]
    total_share = sum(c["relative_contribution_share"] for c in active_controls)
    assert total_share == pytest.approx(1.0, abs=1e-6)


def test_domain_aggregation(client, db):
    """Section 20: Domain aggregation groups controls by category and preserves share totals."""
    org = Organisation(id=uuid.uuid4(), name="CC Org Domain")
    db.add(org)
    db.commit()
    user, token = _make_user_with_role(db, org, Role.RISK_ANALYST)

    assessment, _ = _make_assessment_with_pipeline(
        db, org, user,
        control_responses={"mfa": "intermediate", "pam": "basic", "edr": "basic"},
        simulate=True,
    )

    resp = client.get(
        f"/api/assessments/{assessment.id}/control-contribution",
        headers={"Authorization": f"Bearer {token}"},
    )
    assert resp.status_code == 200
    data = resp.json()

    domains = data["domains"]
    assert len(domains) > 0

    # Total domain relative share equals 1.0 (100%)
    total_domain_share = sum(d["relative_contribution_share"] for d in domains if d["relative_contribution_share"] is not None)
    assert total_domain_share == pytest.approx(1.0, abs=1e-6)

    # Check Identity & Access domain includes both mfa and pam
    ida_domain = next(d for d in domains if d["name"] == "Identity & Access")
    assert ida_domain["controls_count"] == 2
    ida_controls = [c for c in data["controls"] if c["category"] == "Identity & Access"]
    expected_eligible = sum(c["eligible_marginal_contribution"] for c in ida_controls)
    assert ida_domain["eligible_marginal_contribution"] == pytest.approx(expected_eligible, abs=1e-3)


def test_unimplemented_controls(client, db):
    """Section 21: Unimplemented controls are correctly marked."""
    org = Organisation(id=uuid.uuid4(), name="CC Org Unimplemented")
    db.add(org)
    db.commit()
    user, token = _make_user_with_role(db, org, Role.RISK_ANALYST)

    assessment, _ = _make_assessment_with_pipeline(
        db, org, user,
        control_responses={"mfa": "advanced"},  # Only MFA implemented
        simulate=True,
    )

    resp = client.get(
        f"/api/assessments/{assessment.id}/control-contribution",
        headers={"Authorization": f"Bearer {token}"},
    )
    assert resp.status_code == 200
    data = resp.json()

    unimplemented = [c for c in data["controls"] if c["control_code"] != "mfa"]
    assert len(unimplemented) == 9
    for c in unimplemented:
        assert c["maturity_level"] == "not_implemented"
        assert c["marginal_status"] == "unimplemented"
        assert c["raw_marginal_contribution"] == 0.0
        assert c["eligible_marginal_contribution"] == 0.0
        assert c["relative_contribution_share"] == 0.0


def test_lru_cache_repeat_request(client, db):
    """Section 22: Repeat requests for the same simulation run hit in-memory LRU cache."""
    org = Organisation(id=uuid.uuid4(), name="CC Org Cache")
    db.add(org)
    db.commit()
    user, token = _make_user_with_role(db, org, Role.RISK_ANALYST)

    assessment, _ = _make_assessment_with_pipeline(
        db, org, user,
        control_responses={"mfa": "basic"},
        simulate=True,
    )

    # First request: cache miss
    resp1 = client.get(
        f"/api/assessments/{assessment.id}/control-contribution",
        headers={"Authorization": f"Bearer {token}"},
    )
    assert resp1.status_code == 200
    info1 = get_control_contribution_cache_info()
    assert info1.currsize == 1

    # Second request: cache hit
    resp2 = client.get(
        f"/api/assessments/{assessment.id}/control-contribution",
        headers={"Authorization": f"Bearer {token}"},
    )
    assert resp2.status_code == 200
    info2 = get_control_contribution_cache_info()
    assert info2.hits == info1.hits + 1
    assert resp1.json() == resp2.json()


def test_cache_invalidation_with_new_simulation_run(client, db):
    """Section 23: A new SimulationRun UUID naturally invalidates the cache key."""
    org = Organisation(id=uuid.uuid4(), name="CC Org Cache Invalidation")
    db.add(org)
    db.commit()
    user, token = _make_user_with_role(db, org, Role.RISK_ANALYST)

    assessment, run1 = _make_assessment_with_pipeline(
        db, org, user,
        control_responses={"mfa": "basic"},
        simulate=True,
    )

    # Request 1 (tied to run1)
    resp1 = client.get(
        f"/api/assessments/{assessment.id}/control-contribution",
        headers={"Authorization": f"Bearer {token}"},
    )
    assert resp1.status_code == 200
    assert resp1.json()["simulation_run_id"] == str(run1.id)

    # Re-simulate (creates run2 with a new UUID and later completed_at)
    run2 = run_and_persist_simulation(db, assessment.id)
    assert run2.id != run1.id

    # Request 2 (tied to run2)
    resp2 = client.get(
        f"/api/assessments/{assessment.id}/control-contribution",
        headers={"Authorization": f"Bearer {token}"},
    )
    assert resp2.status_code == 200
    assert resp2.json()["simulation_run_id"] == str(run2.id)


def test_terminology_guardrails(client, db):
    """Section 24: Inspect API response payload to ensure prohibited language is absent."""
    org = Organisation(id=uuid.uuid4(), name="CC Org Terminology")
    db.add(org)
    db.commit()
    user, token = _make_user_with_role(db, org, Role.RISK_ANALYST)

    assessment, _ = _make_assessment_with_pipeline(
        db, org, user,
        control_responses={"mfa": "intermediate"},
        simulate=True,
    )

    resp = client.get(
        f"/api/assessments/{assessment.id}/control-contribution",
        headers={"Authorization": f"Bearer {token}"},
    )
    assert resp.status_code == 200
    payload_text = resp.text.lower()

    prohibited = [
        "money saved",
        "savings caused by",
        "caused the reduction",
        "proven synergy",
        "controls reinforcing each other",
        "controls working together to create",
        "defence-in-depth savings",
        "statistically negligible",
        "simulation noise",
        "within simulation variance",
    ]
    for term in prohibited:
        assert term not in payload_text, f"Prohibited term '{term}' exposed in API response payload"


def test_error_handling(client, db):
    """Section 25: Standard repository error handling (404 nonexistent, 422 invalid UUID)."""
    org = Organisation(id=uuid.uuid4(), name="CC Org Error")
    db.add(org)
    db.commit()
    _, token = _make_user_with_role(db, org, Role.RISK_ANALYST)

    # 1. Nonexistent UUID -> 404
    nonexistent_id = uuid.uuid4()
    resp_404 = client.get(
        f"/api/assessments/{nonexistent_id}/control-contribution",
        headers={"Authorization": f"Bearer {token}"},
    )
    assert resp_404.status_code == 404

    # 2. Invalid UUID string -> 422
    resp_422 = client.get(
        "/api/assessments/not-a-valid-uuid/control-contribution",
        headers={"Authorization": f"Bearer {token}"},
    )
    assert resp_422.status_code == 422
