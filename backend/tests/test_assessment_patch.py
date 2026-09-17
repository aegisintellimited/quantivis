"""
Comprehensive integration tests for Assessment Profile & Cyber Budget PATCH endpoint (QUAN-67.2).

Tests cover:
1. Authentication & Security:
   - Unauthenticated rejected (401)
   - Cross-tenant member rejected (403)
   - Executive/read-only rejected (403)
   - Administrator, CISO, Risk Analyst permitted
2. True Partial-Update Semantics:
   - Updating single field leaves all other fields strictly untouched
   - Omitted fields are not cleared or defaulted
   - Explicit null on nullable fields sets None
3. Two-Tier Governance:
   - Group A (annual_cyber_budget) editable in draft, calibrated, and approved
   - Group A edit never resets calibration or approved status
   - Group B (operational scale) editable in draft and calibrated
   - Group B edit in approved rejected with 409 Conflict
   - Group C (informational metadata) editable in all statuses
4. Information Governance:
   - CalibrationReview internal deliberation notes are NEVER exposed
   - Review signoff metadata (reviewed_by_name, reviewed_at) exposed as executive context
5. API Compatibility:
   - /api/assessments/{id} and /api/v1/assessments/{id}
   - GET /api/assessments/{id}?detail=true returns AssessmentDetailOut
   - GET /api/assessments/{id} returns AssessmentOut (backward compatible)
"""
from __future__ import annotations

import uuid
from datetime import datetime, timezone
from decimal import Decimal

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import event
from sqlalchemy.orm import Session

from app.assessment_models import Assessment, CalibrationReview
from app.database import engine, get_db
from app.knowledge_models import KnowledgeBaseVersion
from app.main import app
from app.models import Organisation, OrganisationMembership, Role, User
from app.security import create_access_token, hash_password

REAL_KB_LABEL = "v1.0"


# --- fixtures -----------------------------------------------------------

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


def _make_org(db: Session, name: str = "Patch Test Org") -> Organisation:
    org = Organisation(
        id=uuid.uuid4(),
        name=name,
        industry="Financial Services",
        country="Nigeria",
    )
    db.add(org)
    db.flush()
    return org


def _make_user(db: Session, org: Organisation, role: Role = Role.CISO) -> tuple[User, str]:
    user = User(
        id=uuid.uuid4(),
        email=f"patch-test-{uuid.uuid4()}@gatewaybank.ng",
        hashed_password=hash_password("password123"),
        full_name="Patch Test User",
    )
    db.add(user)
    db.flush()
    membership = OrganisationMembership(
        id=uuid.uuid4(),
        user_id=user.id,
        organisation_id=org.id,
        role=role,
    )
    db.add(membership)
    db.flush()
    token = create_access_token(str(user.id))
    return user, token


def _make_assessment(
    db: Session,
    org: Organisation,
    user: User,
    status: str = "approved",
    annual_cyber_budget: float | None = 500_000_000.0,
) -> Assessment:
    kb = db.query(KnowledgeBaseVersion).filter(KnowledgeBaseVersion.label == REAL_KB_LABEL).one()
    assessment = Assessment(
        id=uuid.uuid4(),
        organisation_id=org.id,
        knowledge_base_version_id=kb.id,
        status=status,
        industry="Financial Services",
        country="Nigeria",
        annual_revenue=Decimal("15000000000"),
        employees=1200,
        customer_count=500000,
        avg_revenue_per_day=Decimal("41095890.41"),
        max_tolerable_outage_hours=Decimal("4.0"),
        annual_cyber_budget=Decimal(str(annual_cyber_budget)) if annual_cyber_budget is not None else None,
        business_units="Retail, Corporate, Treasury",
        cloud_providers="AWS, Azure",
        critical_applications="Core Banking, Payment Gateway",
        critical_third_parties="Switch, Telecoms",
        regulatory_frameworks="CBN, NDPR, PCI-DSS",
        created_by=user.id,
    )
    db.add(assessment)
    db.flush()
    return assessment


def _seed_review(db: Session, assessment: Assessment, reviewer: User, notes: str = "Confidential Review Notes"):
    review = CalibrationReview(
        id=uuid.uuid4(),
        assessment_id=assessment.id,
        reviewed_by=reviewer.id,
        status="approved",
        notes=notes,
        reviewed_at=datetime.now(timezone.utc),
    )
    db.add(review)
    db.flush()
    return review


# --- Tests -------------------------------------------------------------

def test_patch_unauthenticated_rejected(client: TestClient, db: Session):
    org = _make_org(db)
    user, _token = _make_user(db, org)
    assessment = _make_assessment(db, org, user)

    res = client.patch(
        f"/api/assessments/{assessment.id}",
        json={"annual_cyber_budget": 600_000_000.0},
    )
    assert res.status_code == 401


def test_patch_cross_tenant_rejected(client: TestClient, db: Session):
    org1 = _make_org(db, "Org 1")
    org2 = _make_org(db, "Org 2")
    user1, _token1 = _make_user(db, org1)
    _user2, token2 = _make_user(db, org2)
    assessment1 = _make_assessment(db, org1, user1)

    res = client.patch(
        f"/api/assessments/{assessment1.id}",
        headers={"Authorization": f"Bearer {token2}"},
        json={"annual_cyber_budget": 600_000_000.0},
    )
    assert res.status_code == 403


def test_patch_executive_role_forbidden(client: TestClient, db: Session):
    org = _make_org(db)
    user, _token = _make_user(db, org, role=Role.CISO)
    assessment = _make_assessment(db, org, user)

    exec_user, exec_token = _make_user(db, org, role=Role.EXECUTIVE)

    res = client.patch(
        f"/api/assessments/{assessment.id}",
        headers={"Authorization": f"Bearer {exec_token}"},
        json={"annual_cyber_budget": 600_000_000.0},
    )
    assert res.status_code == 403
    assert "permission" in res.json()["detail"].lower()


@pytest.mark.parametrize("role", [Role.ADMINISTRATOR, Role.CISO, Role.RISK_ANALYST])
def test_patch_authorized_roles_succeed(client: TestClient, db: Session, role: Role):
    org = _make_org(db)
    owner, _ = _make_user(db, org)
    assessment = _make_assessment(db, org, owner)

    worker_user, worker_token = _make_user(db, org, role=role)

    res = client.patch(
        f"/api/assessments/{assessment.id}",
        headers={"Authorization": f"Bearer {worker_token}"},
        json={"annual_cyber_budget": 750_000_000.0},
    )
    assert res.status_code == 200
    data = res.json()
    assert float(data["annual_cyber_budget"]) == 750_000_000.0


def test_patch_partial_update_single_field_leaves_all_others_untouched(client: TestClient, db: Session):
    org = _make_org(db)
    user, token = _make_user(db, org)
    assessment = _make_assessment(db, org, user, status="draft")

    orig_revenue = assessment.annual_revenue
    orig_employees = assessment.employees
    orig_industry = assessment.industry
    orig_country = assessment.country

    res = client.patch(
        f"/api/assessments/{assessment.id}",
        headers={"Authorization": f"Bearer {token}"},
        json={"annual_cyber_budget": 999_000_000.0},
    )
    assert res.status_code == 200
    data = res.json()

    # Changed field
    assert float(data["annual_cyber_budget"]) == 999_000_000.0

    # Untouched fields
    assert Decimal(str(data["annual_revenue"])) == orig_revenue
    assert data["employees"] == orig_employees
    assert data["industry"] == orig_industry
    assert data["country"] == orig_country

    # Verify in DB
    db.refresh(assessment)
    assert assessment.annual_cyber_budget == Decimal("999000000.0")
    assert assessment.annual_revenue == orig_revenue
    assert assessment.employees == orig_employees


def test_patch_explicit_null_on_nullable_field_sets_none(client: TestClient, db: Session):
    org = _make_org(db)
    user, token = _make_user(db, org)
    assessment = _make_assessment(db, org, user, status="draft")

    assert assessment.annual_cyber_budget is not None

    res = client.patch(
        f"/api/assessments/{assessment.id}",
        headers={"Authorization": f"Bearer {token}"},
        json={"annual_cyber_budget": None},
    )
    assert res.status_code == 200
    data = res.json()
    assert data["annual_cyber_budget"] is None

    db.refresh(assessment)
    assert assessment.annual_cyber_budget is None


def test_patch_group_a_budget_update_in_approved_preserves_approved_status(client: TestClient, db: Session):
    org = _make_org(db)
    user, token = _make_user(db, org)
    assessment = _make_assessment(db, org, user, status="approved", annual_cyber_budget=500_000_000.0)

    res = client.patch(
        f"/api/assessments/{assessment.id}",
        headers={"Authorization": f"Bearer {token}"},
        json={"annual_cyber_budget": 850_000_000.0},
    )
    assert res.status_code == 200
    data = res.json()
    assert data["status"] == "approved"
    assert float(data["annual_cyber_budget"]) == 850_000_000.0

    db.refresh(assessment)
    assert assessment.status == "approved"
    assert assessment.annual_cyber_budget == Decimal("850000000.0")


def test_patch_group_b_operational_scale_in_draft_succeeds(client: TestClient, db: Session):
    org = _make_org(db)
    user, token = _make_user(db, org)
    assessment = _make_assessment(db, org, user, status="draft")

    res = client.patch(
        f"/api/assessments/{assessment.id}",
        headers={"Authorization": f"Bearer {token}"},
        json={
            "annual_revenue": 20_000_000_000.0,
            "employees": 1500,
            "customer_count": 600000,
            "avg_revenue_per_day": 54794520.55,
            "max_tolerable_outage_hours": 6.0,
        },
    )
    assert res.status_code == 200
    data = res.json()
    assert float(data["annual_revenue"]) == 20_000_000_000.0
    assert data["employees"] == 1500
    assert data["customer_count"] == 600000
    assert float(data["avg_revenue_per_day"]) == 54794520.55
    assert float(data["max_tolerable_outage_hours"]) == 6.0


def test_patch_group_b_operational_scale_in_calibrated_succeeds(client: TestClient, db: Session):
    org = _make_org(db)
    user, token = _make_user(db, org)
    assessment = _make_assessment(db, org, user, status="calibrated")

    res = client.patch(
        f"/api/assessments/{assessment.id}",
        headers={"Authorization": f"Bearer {token}"},
        json={"employees": 2000},
    )
    assert res.status_code == 200
    data = res.json()
    assert data["employees"] == 2000
    assert data["status"] == "calibrated"


def test_patch_group_b_operational_scale_in_approved_returns_409(client: TestClient, db: Session):
    org = _make_org(db)
    user, token = _make_user(db, org)
    assessment = _make_assessment(db, org, user, status="approved")

    # Attempt to change employees
    res = client.patch(
        f"/api/assessments/{assessment.id}",
        headers={"Authorization": f"Bearer {token}"},
        json={"employees": 2500},
    )
    assert res.status_code == 409
    assert "locked after approval" in res.json()["detail"].lower()

    # Attempt to change annual_revenue
    res2 = client.patch(
        f"/api/assessments/{assessment.id}",
        headers={"Authorization": f"Bearer {token}"},
        json={"annual_revenue": 30_000_000_000.0},
    )
    assert res2.status_code == 409
    assert "locked after approval" in res2.json()["detail"].lower()


def test_patch_group_c_informational_metadata_in_approved_succeeds(client: TestClient, db: Session):
    org = _make_org(db)
    user, token = _make_user(db, org)
    assessment = _make_assessment(db, org, user, status="approved")

    res = client.patch(
        f"/api/assessments/{assessment.id}",
        headers={"Authorization": f"Bearer {token}"},
        json={
            "cloud_providers": "AWS, Azure, GCP",
            "regulatory_frameworks": "CBN, NDPR, PCI-DSS, ISO 27001",
        },
    )
    assert res.status_code == 200
    data = res.json()
    assert data["cloud_providers"] == "AWS, Azure, GCP"
    assert data["regulatory_frameworks"] == "CBN, NDPR, PCI-DSS, ISO 27001"
    assert data["status"] == "approved"


def test_patch_internal_review_notes_are_never_exposed(client: TestClient, db: Session):
    org = _make_org(db)
    user, token = _make_user(db, org)
    assessment = _make_assessment(db, org, user, status="approved")

    secret_review_note = "CONFIDENTIAL_BOARD_NOTE_DO_NOT_EXPOSE_9981"
    _seed_review(db, assessment, user, notes=secret_review_note)

    res = client.patch(
        f"/api/assessments/{assessment.id}",
        headers={"Authorization": f"Bearer {token}"},
        json={"annual_cyber_budget": 900_000_000.0},
    )
    assert res.status_code == 200
    assert secret_review_note not in res.text
    data = res.json()
    assert "notes" not in data
    # Signoff metadata is exposed as executive context
    assert data["reviewed_by_name"] == user.full_name
    assert data["reviewed_at"] is not None


def test_patch_v1_route_alias(client: TestClient, db: Session):
    org = _make_org(db)
    user, token = _make_user(db, org)
    assessment = _make_assessment(db, org, user)

    res = client.patch(
        f"/api/v1/assessments/{assessment.id}",
        headers={"Authorization": f"Bearer {token}"},
        json={"annual_cyber_budget": 650_000_000.0},
    )
    assert res.status_code == 200
    assert float(res.json()["annual_cyber_budget"]) == 650_000_000.0


def test_get_assessment_with_and_without_detail_flag(client: TestClient, db: Session):
    org = _make_org(db)
    user, token = _make_user(db, org)
    assessment = _make_assessment(db, org, user, status="approved")
    _seed_review(db, assessment, user, notes="Private note")

    # Without detail flag: returns minimal AssessmentOut
    res_minimal = client.get(
        f"/api/assessments/{assessment.id}",
        headers={"Authorization": f"Bearer {token}"},
    )
    assert res_minimal.status_code == 200
    min_data = res_minimal.json()
    assert min_data == {"id": str(assessment.id), "status": "approved"}

    # With detail=true: returns AssessmentDetailOut
    res_detail = client.get(
        f"/api/assessments/{assessment.id}?detail=true",
        headers={"Authorization": f"Bearer {token}"},
    )
    assert res_detail.status_code == 200
    detail_data = res_detail.json()
    assert detail_data["id"] == str(assessment.id)
    assert detail_data["status"] == "approved"
    assert detail_data["industry"] == "Financial Services"
    assert detail_data["employees"] == 1200
    assert detail_data["reviewed_by_name"] == user.full_name
    assert "notes" not in detail_data
