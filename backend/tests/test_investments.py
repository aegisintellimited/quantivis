"""
Tests for Security Investment Data Model & CRUD (QUAN-54).

TestClient-based against real PostgreSQL (aeg8_test) via outer-transaction
savepoint rollback, matching test_assessments.py and test_calibration_engine.py.
Auth is NOT mocked: real JWTs are created and verified against real User
and OrganisationMembership records.
"""
from __future__ import annotations

import uuid
from datetime import date, timedelta
from decimal import Decimal

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import event
from sqlalchemy.orm import Session

from app.assessment_models import Assessment
from app.database import engine, get_db
from app.investment_models import SecurityInvestment
from app.knowledge_models import Control, KnowledgeBaseVersion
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


def _make_user_with_role(db: Session, org: Organisation, role: Role) -> tuple[User, str]:
    user = User(
        id=uuid.uuid4(),
        email=f"inv-test-{uuid.uuid4()}@example.invalid",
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


def _make_assessment(db: Session, org: Organisation, user: User) -> Assessment:
    kb = db.query(KnowledgeBaseVersion).filter(KnowledgeBaseVersion.label == REAL_KB_LABEL).one()
    assessment = Assessment(
        id=uuid.uuid4(),
        organisation_id=org.id,
        knowledge_base_version_id=kb.id,
        status="draft",
        created_by=user.id,
    )
    db.add(assessment)
    db.commit()
    return assessment


# --- Model & Schema Validation Tests -------------------------------------

def test_create_investment_opex_success(client: TestClient, db: Session):
    org = Organisation(id=uuid.uuid4(), name="Invest Org")
    db.add(org)
    db.flush()
    ciso_user, ciso_token = _make_user_with_role(db, org, Role.CISO)
    assessment = _make_assessment(db, org, ciso_user)

    payload = {
        "name": "CrowdStrike Falcon Licence",
        "category": "product_licence",
        "cost_type": "OPEX",
        "amount": 125000.50,
        "currency": "USD",
        "period_start": "2026-01-01",
        "period_end": "2026-12-31",
        "control_code": "edr",
        "is_reference_cost": False,
        "notes": "Annual enterprise licence subscription",
    }

    res = client.post(
        f"/api/assessments/{assessment.id}/investments",
        json=payload,
        headers={"Authorization": f"Bearer {ciso_token}"},
    )
    assert res.status_code == 201, res.text
    data = res.json()
    assert data["name"] == "CrowdStrike Falcon Licence"
    assert data["category"] == "product_licence"
    assert data["cost_type"] == "OPEX"
    assert data["amount"] == 125000.50
    assert data["currency"] == "USD"
    assert data["period_start"] == "2026-01-01"
    assert data["period_end"] == "2026-12-31"
    assert data["amortisation_years"] is None
    assert data["control_code"] == "edr"
    assert data["is_reference_cost"] is False
    assert data["notes"] == "Annual enterprise licence subscription"
    assert data["created_by"] == str(ciso_user.id)
    assert "id" in data
    assert "created_at" in data
    assert "updated_at" in data

    # Verify real DB persistence
    db_inv = db.get(SecurityInvestment, uuid.UUID(data["id"]))
    assert db_inv is not None
    assert db_inv.name == "CrowdStrike Falcon Licence"
    assert db_inv.amount == Decimal("125000.50")
    assert db_inv.cost_type == "OPEX"


def test_create_investment_capex_success(client: TestClient, db: Session):
    org = Organisation(id=uuid.uuid4(), name="Invest Org CAPEX")
    db.add(org)
    db.flush()
    ciso_user, ciso_token = _make_user_with_role(db, org, Role.CISO)
    assessment = _make_assessment(db, org, ciso_user)

    payload = {
        "name": "Hardware HSM Cluster",
        "category": "infrastructure",
        "cost_type": "capex",
        "amount": 350000.00,
        "currency": "ngn",  # test case-normalization
        "period_start": "2026-03-01",
        "amortisation_years": 5,
        "control_code": "pam",
        "is_reference_cost": False,
    }

    res = client.post(
        f"/api/assessments/{assessment.id}/investments",
        json=payload,
        headers={"Authorization": f"Bearer {ciso_token}"},
    )
    assert res.status_code == 201, res.text
    data = res.json()
    assert data["cost_type"] == "CAPEX"
    assert data["currency"] == "NGN"
    assert data["amortisation_years"] == 5
    assert data["period_end"] is None


def test_create_investment_reference_cost_flag(client: TestClient, db: Session):
    org = Organisation(id=uuid.uuid4(), name="Ref Cost Org")
    db.add(org)
    db.flush()
    admin_user, admin_token = _make_user_with_role(db, org, Role.ADMINISTRATOR)
    assessment = _make_assessment(db, org, admin_user)

    payload = {
        "name": "Typical Industry EDR Cost Benchmark",
        "category": "product_licence",
        "cost_type": "OPEX",
        "amount": 75000.00,
        "currency": "USD",
        "period_start": "2026-01-01",
        "period_end": "2026-12-31",
        "control_code": "edr",
        "is_reference_cost": True,
        "notes": "Source: Benchmark reference estimate",
    }

    res = client.post(
        f"/api/assessments/{assessment.id}/investments",
        json=payload,
        headers={"Authorization": f"Bearer {admin_token}"},
    )
    assert res.status_code == 201, res.text
    data = res.json()
    assert data["is_reference_cost"] is True


def test_create_investment_programme_level_no_control_code(client: TestClient, db: Session):
    org = Organisation(id=uuid.uuid4(), name="Programme Org")
    db.add(org)
    db.flush()
    ciso_user, ciso_token = _make_user_with_role(db, org, Role.CISO)
    assessment = _make_assessment(db, org, ciso_user)

    payload = {
        "name": "Annual Security Program Audit & Governance",
        "category": "professional_services",
        "cost_type": "OPEX",
        "amount": 50000.00,
        "currency": "EUR",
        "period_start": "2026-06-01",
        "period_end": "2026-12-31",
        "control_code": None,  # Not tied to a specific control
    }

    res = client.post(
        f"/api/assessments/{assessment.id}/investments",
        json=payload,
        headers={"Authorization": f"Bearer {ciso_token}"},
    )
    assert res.status_code == 201, res.text
    assert res.json()["control_code"] is None


def test_create_investment_invalid_control_code_rejected(client: TestClient, db: Session):
    org = Organisation(id=uuid.uuid4(), name="Invalid Control Org")
    db.add(org)
    db.flush()
    ciso_user, ciso_token = _make_user_with_role(db, org, Role.CISO)
    assessment = _make_assessment(db, org, ciso_user)

    payload = {
        "name": "Bogus Control Spend",
        "category": "product_licence",
        "cost_type": "OPEX",
        "amount": 10000.00,
        "currency": "USD",
        "period_start": "2026-01-01",
        "period_end": "2026-12-31",
        "control_code": "non_existent_control_xyz",
    }

    res = client.post(
        f"/api/assessments/{assessment.id}/investments",
        json=payload,
        headers={"Authorization": f"Bearer {ciso_token}"},
    )
    assert res.status_code == 422
    assert "not valid for Knowledge Base version" in res.text


def test_validation_amount_must_be_positive(client: TestClient, db: Session):
    org = Organisation(id=uuid.uuid4(), name="Zero Amount Org")
    db.add(org)
    db.flush()
    ciso_user, ciso_token = _make_user_with_role(db, org, Role.CISO)
    assessment = _make_assessment(db, org, ciso_user)

    payload = {
        "name": "Zero Dollar Tool",
        "category": "product_licence",
        "cost_type": "OPEX",
        "amount": 0.00,
        "currency": "USD",
        "period_start": "2026-01-01",
        "period_end": "2026-12-31",
    }

    res = client.post(
        f"/api/assessments/{assessment.id}/investments",
        json=payload,
        headers={"Authorization": f"Bearer {ciso_token}"},
    )
    assert res.status_code == 422


def test_validation_currency_format(client: TestClient, db: Session):
    org = Organisation(id=uuid.uuid4(), name="Currency Org")
    db.add(org)
    db.flush()
    ciso_user, ciso_token = _make_user_with_role(db, org, Role.CISO)
    assessment = _make_assessment(db, org, ciso_user)

    base = {
        "name": "Tool",
        "category": "product_licence",
        "cost_type": "OPEX",
        "amount": 1000.00,
        "period_start": "2026-01-01",
        "period_end": "2026-12-31",
    }

    for bad_curr in ["US", "USDD", "123", "$$$"]:
        res = client.post(
            f"/api/assessments/{assessment.id}/investments",
            json={**base, "currency": bad_curr},
            headers={"Authorization": f"Bearer {ciso_token}"},
        )
        assert res.status_code == 422


def test_validation_opex_requires_period_end_after_start(client: TestClient, db: Session):
    org = Organisation(id=uuid.uuid4(), name="Period Org")
    db.add(org)
    db.flush()
    ciso_user, ciso_token = _make_user_with_role(db, org, Role.CISO)
    assessment = _make_assessment(db, org, ciso_user)

    # Missing period_end
    res1 = client.post(
        f"/api/assessments/{assessment.id}/investments",
        json={
            "name": "Tool",
            "category": "product_licence",
            "cost_type": "OPEX",
            "amount": 1000.00,
            "currency": "USD",
            "period_start": "2026-01-01",
        },
        headers={"Authorization": f"Bearer {ciso_token}"},
    )
    assert res1.status_code == 422

    # period_end <= period_start
    res2 = client.post(
        f"/api/assessments/{assessment.id}/investments",
        json={
            "name": "Tool",
            "category": "product_licence",
            "cost_type": "OPEX",
            "amount": 1000.00,
            "currency": "USD",
            "period_start": "2026-06-01",
            "period_end": "2026-05-01",
        },
        headers={"Authorization": f"Bearer {ciso_token}"},
    )
    assert res2.status_code == 422


def test_validation_opex_forbids_amortisation(client: TestClient, db: Session):
    org = Organisation(id=uuid.uuid4(), name="Amort Org")
    db.add(org)
    db.flush()
    ciso_user, ciso_token = _make_user_with_role(db, org, Role.CISO)
    assessment = _make_assessment(db, org, ciso_user)

    res = client.post(
        f"/api/assessments/{assessment.id}/investments",
        json={
            "name": "Tool",
            "category": "product_licence",
            "cost_type": "OPEX",
            "amount": 1000.00,
            "currency": "USD",
            "period_start": "2026-01-01",
            "period_end": "2026-12-31",
            "amortisation_years": 3,
        },
        headers={"Authorization": f"Bearer {ciso_token}"},
    )
    assert res.status_code == 422


def test_validation_capex_requires_amortisation(client: TestClient, db: Session):
    org = Organisation(id=uuid.uuid4(), name="Capex Amort Org")
    db.add(org)
    db.flush()
    ciso_user, ciso_token = _make_user_with_role(db, org, Role.CISO)
    assessment = _make_assessment(db, org, ciso_user)

    res = client.post(
        f"/api/assessments/{assessment.id}/investments",
        json={
            "name": "Appliance",
            "category": "infrastructure",
            "cost_type": "CAPEX",
            "amount": 50000.00,
            "currency": "USD",
            "period_start": "2026-01-01",
            # missing amortisation_years
        },
        headers={"Authorization": f"Bearer {ciso_token}"},
    )
    assert res.status_code == 422


# --- CRUD Endpoints & Scoping Tests --------------------------------------

def test_list_investments_scoped_to_assessment(client: TestClient, db: Session):
    org = Organisation(id=uuid.uuid4(), name="List Org")
    db.add(org)
    db.flush()
    ciso_user, ciso_token = _make_user_with_role(db, org, Role.CISO)
    assessment_1 = _make_assessment(db, org, ciso_user)
    assessment_2 = _make_assessment(db, org, ciso_user)

    # Add 2 to assessment 1
    for name in ["Inv 1", "Inv 2"]:
        client.post(
            f"/api/assessments/{assessment_1.id}/investments",
            json={
                "name": name,
                "category": "mssp",
                "cost_type": "OPEX",
                "amount": 10000,
                "currency": "USD",
                "period_start": "2026-01-01",
                "period_end": "2026-12-31",
            },
            headers={"Authorization": f"Bearer {ciso_token}"},
        )

    # Add 1 to assessment 2
    client.post(
        f"/api/assessments/{assessment_2.id}/investments",
        json={
            "name": "Inv Other",
            "category": "mssp",
            "cost_type": "OPEX",
            "amount": 20000,
            "currency": "USD",
            "period_start": "2026-01-01",
            "period_end": "2026-12-31",
        },
        headers={"Authorization": f"Bearer {ciso_token}"},
    )

    # List assessment 1
    res1 = client.get(
        f"/api/assessments/{assessment_1.id}/investments",
        headers={"Authorization": f"Bearer {ciso_token}"},
    )
    assert res1.status_code == 200
    names1 = [inv["name"] for inv in res1.json()]
    assert len(names1) == 2
    assert "Inv Other" not in names1

    # List assessment 2
    res2 = client.get(
        f"/api/assessments/{assessment_2.id}/investments",
        headers={"Authorization": f"Bearer {ciso_token}"},
    )
    assert res2.status_code == 200
    assert len(res2.json()) == 1
    assert res2.json()[0]["name"] == "Inv Other"


def test_get_investment_by_id_and_cross_assessment_isolation(client: TestClient, db: Session):
    org = Organisation(id=uuid.uuid4(), name="Isolation Org")
    db.add(org)
    db.flush()
    ciso_user, ciso_token = _make_user_with_role(db, org, Role.CISO)
    assessment_1 = _make_assessment(db, org, ciso_user)
    assessment_2 = _make_assessment(db, org, ciso_user)

    res = client.post(
        f"/api/assessments/{assessment_1.id}/investments",
        json={
            "name": "Assessment 1 Investment",
            "category": "product_licence",
            "cost_type": "OPEX",
            "amount": 15000,
            "currency": "USD",
            "period_start": "2026-01-01",
            "period_end": "2026-12-31",
        },
        headers={"Authorization": f"Bearer {ciso_token}"},
    )
    inv_id = res.json()["id"]

    # Retrieve through assessment 1 -> 200
    get_res1 = client.get(
        f"/api/assessments/{assessment_1.id}/investments/{inv_id}",
        headers={"Authorization": f"Bearer {ciso_token}"},
    )
    assert get_res1.status_code == 200
    assert get_res1.json()["name"] == "Assessment 1 Investment"

    # Retrieve same investment ID through assessment 2 -> 404 (strictly scoped)
    get_res2 = client.get(
        f"/api/assessments/{assessment_2.id}/investments/{inv_id}",
        headers={"Authorization": f"Bearer {ciso_token}"},
    )
    assert get_res2.status_code == 404


def test_update_investment_success_and_financial_validation(client: TestClient, db: Session):
    org = Organisation(id=uuid.uuid4(), name="Update Org")
    db.add(org)
    db.flush()
    ciso_user, ciso_token = _make_user_with_role(db, org, Role.CISO)
    assessment = _make_assessment(db, org, ciso_user)

    res = client.post(
        f"/api/assessments/{assessment.id}/investments",
        json={
            "name": "Initial Name",
            "category": "product_licence",
            "cost_type": "OPEX",
            "amount": 50000,
            "currency": "USD",
            "period_start": "2026-01-01",
            "period_end": "2026-12-31",
            "control_code": "mfa",
        },
        headers={"Authorization": f"Bearer {ciso_token}"},
    )
    inv_id = res.json()["id"]
    created_at = res.json()["created_at"]

    # Update fields
    upd_res = client.put(
        f"/api/assessments/{assessment.id}/investments/{inv_id}",
        json={
            "name": "Updated Name",
            "amount": 55000.75,
            "control_code": "pam",
            "notes": "Contract renewed with 10% price uplift",
        },
        headers={"Authorization": f"Bearer {ciso_token}"},
    )
    assert upd_res.status_code == 200
    updated_data = upd_res.json()
    assert updated_data["name"] == "Updated Name"
    assert updated_data["amount"] == 55000.75
    assert updated_data["control_code"] == "pam"
    assert updated_data["notes"] == "Contract renewed with 10% price uplift"
    assert updated_data["created_at"] == created_at
    assert updated_data["created_by"] == str(ciso_user.id)

    # Invalid update: changing period_end to be before period_start
    bad_res = client.put(
        f"/api/assessments/{assessment.id}/investments/{inv_id}",
        json={"period_end": "2025-12-31"},
        headers={"Authorization": f"Bearer {ciso_token}"},
    )
    assert bad_res.status_code == 422


def test_delete_investment_success(client: TestClient, db: Session):
    org = Organisation(id=uuid.uuid4(), name="Delete Org")
    db.add(org)
    db.flush()
    ciso_user, ciso_token = _make_user_with_role(db, org, Role.CISO)
    assessment = _make_assessment(db, org, ciso_user)

    res = client.post(
        f"/api/assessments/{assessment.id}/investments",
        json={
            "name": "To Be Deleted",
            "category": "professional_services",
            "cost_type": "OPEX",
            "amount": 20000,
            "currency": "USD",
            "period_start": "2026-01-01",
            "period_end": "2026-12-31",
        },
        headers={"Authorization": f"Bearer {ciso_token}"},
    )
    inv_id = res.json()["id"]

    del_res = client.delete(
        f"/api/assessments/{assessment.id}/investments/{inv_id}",
        headers={"Authorization": f"Bearer {ciso_token}"},
    )
    assert del_res.status_code == 204

    # Subsequent GET returns 404
    get_res = client.get(
        f"/api/assessments/{assessment.id}/investments/{inv_id}",
        headers={"Authorization": f"Bearer {ciso_token}"},
    )
    assert get_res.status_code == 404


# --- Permission Tests ----------------------------------------------------

@pytest.mark.parametrize("role", [Role.CISO, Role.ADMINISTRATOR])
def test_write_endpoints_ciso_and_admin_allowed(client: TestClient, db: Session, role: Role):
    org = Organisation(id=uuid.uuid4(), name=f"Write Allowed {role.value}")
    db.add(org)
    db.flush()
    user, token = _make_user_with_role(db, org, role)
    assessment = _make_assessment(db, org, user)

    res = client.post(
        f"/api/assessments/{assessment.id}/investments",
        json={
            "name": f"Spend by {role.value}",
            "category": "internal_headcount",
            "cost_type": "OPEX",
            "amount": 100000,
            "currency": "GBP",
            "period_start": "2026-01-01",
            "period_end": "2026-12-31",
        },
        headers={"Authorization": f"Bearer {token}"},
    )
    assert res.status_code == 201, res.text


@pytest.mark.parametrize("role", [Role.RISK_ANALYST, Role.EXECUTIVE])
def test_write_endpoints_analyst_and_exec_forbidden(client: TestClient, db: Session, role: Role):
    org = Organisation(id=uuid.uuid4(), name=f"Write Forbidden {role.value}")
    db.add(org)
    db.flush()
    ciso_user, ciso_token = _make_user_with_role(db, org, Role.CISO)
    user, token = _make_user_with_role(db, org, role)
    assessment = _make_assessment(db, org, ciso_user)

    # 1. POST
    post_res = client.post(
        f"/api/assessments/{assessment.id}/investments",
        json={
            "name": "Unauthorized Create",
            "category": "mssp",
            "cost_type": "OPEX",
            "amount": 10000,
            "currency": "USD",
            "period_start": "2026-01-01",
            "period_end": "2026-12-31",
        },
        headers={"Authorization": f"Bearer {token}"},
    )
    assert post_res.status_code == 403
    assert post_res.json()["detail"] == "You do not have permission to perform this action."

    # Create an investment as CISO to test PUT and DELETE
    create_res = client.post(
        f"/api/assessments/{assessment.id}/investments",
        json={
            "name": "CISO Created",
            "category": "mssp",
            "cost_type": "OPEX",
            "amount": 10000,
            "currency": "USD",
            "period_start": "2026-01-01",
            "period_end": "2026-12-31",
        },
        headers={"Authorization": f"Bearer {ciso_token}"},
    )
    inv_id = create_res.json()["id"]

    # 2. PUT
    put_res = client.put(
        f"/api/assessments/{assessment.id}/investments/{inv_id}",
        json={"name": "Unauthorized Update"},
        headers={"Authorization": f"Bearer {token}"},
    )
    assert put_res.status_code == 403

    # 3. DELETE
    del_res = client.delete(
        f"/api/assessments/{assessment.id}/investments/{inv_id}",
        headers={"Authorization": f"Bearer {token}"},
    )
    assert del_res.status_code == 403


@pytest.mark.parametrize("role", [Role.RISK_ANALYST, Role.EXECUTIVE, Role.CISO, Role.ADMINISTRATOR])
def test_read_endpoints_all_four_roles_allowed(client: TestClient, db: Session, role: Role):
    org = Organisation(id=uuid.uuid4(), name=f"Read Allowed {role.value}")
    db.add(org)
    db.flush()
    ciso_user, ciso_token = _make_user_with_role(db, org, Role.CISO)
    user, token = _make_user_with_role(db, org, role)
    assessment = _make_assessment(db, org, ciso_user)

    create_res = client.post(
        f"/api/assessments/{assessment.id}/investments",
        json={
            "name": "Visible Investment",
            "category": "product_licence",
            "cost_type": "OPEX",
            "amount": 45000,
            "currency": "USD",
            "period_start": "2026-01-01",
            "period_end": "2026-12-31",
        },
        headers={"Authorization": f"Bearer {ciso_token}"},
    )
    inv_id = create_res.json()["id"]

    # List
    list_res = client.get(
        f"/api/assessments/{assessment.id}/investments",
        headers={"Authorization": f"Bearer {token}"},
    )
    assert list_res.status_code == 200
    assert len(list_res.json()) == 1

    # Get by ID
    get_res = client.get(
        f"/api/assessments/{assessment.id}/investments/{inv_id}",
        headers={"Authorization": f"Bearer {token}"},
    )
    assert get_res.status_code == 200
    assert get_res.json()["name"] == "Visible Investment"


def test_non_member_forbidden(client: TestClient, db: Session):
    org1 = Organisation(id=uuid.uuid4(), name="Org 1")
    org2 = Organisation(id=uuid.uuid4(), name="Org 2")
    db.add_all([org1, org2])
    db.flush()
    user1, token1 = _make_user_with_role(db, org1, Role.CISO)
    user2, token2 = _make_user_with_role(db, org2, Role.CISO)
    assessment = _make_assessment(db, org1, user1)

    # User 2 tries to access Org 1's assessment investments
    res = client.get(
        f"/api/assessments/{assessment.id}/investments",
        headers={"Authorization": f"Bearer {token2}"},
    )
    assert res.status_code == 403
    assert res.json()["detail"] == "Not a member of this assessment's organisation."


def test_cascade_delete_with_assessment(client: TestClient, db: Session):
    org = Organisation(id=uuid.uuid4(), name="Cascade Org")
    db.add(org)
    db.flush()
    ciso_user, ciso_token = _make_user_with_role(db, org, Role.CISO)
    assessment = _make_assessment(db, org, ciso_user)

    res = client.post(
        f"/api/assessments/{assessment.id}/investments",
        json={
            "name": "Cascade Investment",
            "category": "product_licence",
            "cost_type": "OPEX",
            "amount": 25000,
            "currency": "USD",
            "period_start": "2026-01-01",
            "period_end": "2026-12-31",
        },
        headers={"Authorization": f"Bearer {ciso_token}"},
    )
    inv_id = uuid.UUID(res.json()["id"])
    assert db.get(SecurityInvestment, inv_id) is not None

    # Delete assessment
    db.delete(assessment)
    db.flush()

    # Investment should be cascaded
    assert db.get(SecurityInvestment, inv_id) is None


def test_database_check_constraints_enforced(db: Session):
    """QUAN-54 / Migration 0011: Verify database-level CHECK constraints directly via SQL."""
    from sqlalchemy.exc import IntegrityError
    from datetime import datetime, timezone

    org = Organisation(id=uuid.uuid4(), name="Constraint Test Org")
    db.add(org)
    db.flush()
    user, _ = _make_user_with_role(db, org, Role.CISO)
    assessment = _make_assessment(db, org, user)

    # 1. Negative or zero amount rejected by DB
    for bad_amount in [Decimal("0"), Decimal("-100")]:
        inv_bad_amount = SecurityInvestment(
            id=uuid.uuid4(),
            assessment_id=assessment.id,
            name="Bad Amount",
            category="product_licence",
            cost_type="OPEX",
            amount=bad_amount,
            currency="USD",
            period_start=date(2026, 1, 1),
            period_end=date(2026, 12, 31),
            created_by=user.id,
        )
        db.add(inv_bad_amount)
        with pytest.raises(IntegrityError) as exc_info:
            db.flush()
        assert "ck_security_investments_amount_positive" in str(exc_info.value)
        db.rollback()

    # 2. Invalid cost_type rejected by DB
    inv_bad_cost_type = SecurityInvestment(
        id=uuid.uuid4(),
        assessment_id=assessment.id,
        name="Bad Cost Type",
        category="product_licence",
        cost_type="SUBSCRIPTION",
        amount=Decimal("1000.00"),
        currency="USD",
        period_start=date(2026, 1, 1),
        period_end=date(2026, 12, 31),
        created_by=user.id,
    )
    db.add(inv_bad_cost_type)
    with pytest.raises(IntegrityError) as exc_info:
        db.flush()
    assert "ck_security_investments_cost_type_valid" in str(exc_info.value)
    db.rollback()

    # 3. Invalid category rejected by DB
    inv_bad_cat = SecurityInvestment(
        id=uuid.uuid4(),
        assessment_id=assessment.id,
        name="Bad Category",
        category="marketing",
        cost_type="OPEX",
        amount=Decimal("1000.00"),
        currency="USD",
        period_start=date(2026, 1, 1),
        period_end=date(2026, 12, 31),
        created_by=user.id,
    )
    db.add(inv_bad_cat)
    with pytest.raises(IntegrityError) as exc_info:
        db.flush()
    assert "ck_security_investments_category_valid" in str(exc_info.value)
    db.rollback()

    # 4. Invalid currency length rejected by DB
    inv_bad_curr = SecurityInvestment(
        id=uuid.uuid4(),
        assessment_id=assessment.id,
        name="Bad Currency",
        category="product_licence",
        cost_type="OPEX",
        amount=Decimal("1000.00"),
        currency="US",
        period_start=date(2026, 1, 1),
        period_end=date(2026, 12, 31),
        created_by=user.id,
    )
    db.add(inv_bad_curr)
    with pytest.raises(IntegrityError) as exc_info:
        db.flush()
    assert "ck_security_investments_currency_length" in str(exc_info.value)
    db.rollback()

