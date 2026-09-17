"""
Comprehensive integration tests for Authoritative Executive Export endpoint (QUAN-68.1).

Tests cover:
1. Endpoint behavior:
   - GET /api/assessments/{id}/export?format=json
   - GET /api/assessments/{id}/export?format=csv
   - GET /api/v1/assessments/{id}/export (v1 route alias)
2. Security & Boundaries:
   - Unauthenticated rejected (401)
   - Cross-tenant member rejected (403)
   - All 4 roles in tenant permitted (ADMINISTRATOR, CISO, RISK_ANALYST, EXECUTIVE)
   - Nonexistent assessment handled consistently (404)
   - Unsupported format returns 400 Bad Request
3. Structure & Provenance:
   - JSON export envelope contains approved fields
   - Provenance reuses QUAN-71 / ADR-022 quad envelope
   - Internal review notes strictly NOT exposed
4. Numerical Integrity:
   - RFC 4180 CSV compliance (CRLF, deterministic headers, deterministic scenario ordering)
   - Exact reconciliation against authoritative simulation and programme value outputs
   - Zero independent calculation or re-derivation
"""
from __future__ import annotations

import csv
import io
import uuid
from datetime import date, datetime, timezone
from decimal import Decimal

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import event
from sqlalchemy.orm import Session

from app.assessment_models import Assessment, CalibrationReview
from app.database import engine, get_db
from app.investment_analysis import calculate_remaining_budget_headroom
from app.investment_models import SecurityInvestment
from app.knowledge_models import KnowledgeBaseVersion, RiskModel
from app.main import app
from app.models import Organisation, OrganisationMembership, Role, User
from app.programme_value import compute_programme_value
from app.security import create_access_token, hash_password
from app.simulation_models import SimulationRun, SimulationScenarioResult
from app.simulation_reader import get_latest_simulation_run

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


def _make_org(db: Session, name: str = "Export Test Org") -> Organisation:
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
        email=f"export-test-{uuid.uuid4()}@gatewaybank.ng",
        hashed_password=hash_password("password123"),
        full_name="Export Test User",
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
        avg_revenue_per_day=Decimal("41000000"),
        max_tolerable_outage_hours=Decimal("4"),
        annual_cyber_budget=Decimal(str(annual_cyber_budget)) if annual_cyber_budget is not None else None,
        business_units="Retail, Corporate Banking",
        cloud_providers="AWS, Azure",
        critical_applications="Core Banking System",
        critical_third_parties="Payment Gateway Ltd",
        regulatory_frameworks="NDPA, CBN Cybersecurity Guidelines",
        created_by=user.id,
    )
    db.add(assessment)
    db.flush()
    return assessment


def _seed_simulation_with_scenarios(
    db: Session,
    assessment: Assessment,
    baseline_eal: float = 120_000_000.0,
    residual_eal: float = 45_000_000.0,
) -> SimulationRun:
    risk_models = (
        db.query(RiskModel)
        .filter(RiskModel.knowledge_base_version_id == assessment.knowledge_base_version_id)
        .order_by(RiskModel.sequence_number)
        .all()
    )
    assert len(risk_models) >= 2, "Expected at least 2 risk models in real KB"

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
        eal_mean=Decimal(str(residual_eal)),
        eal_median=Decimal(str(residual_eal * 0.9)),
        p95=Decimal(str(residual_eal * 2.5)),
        p99=Decimal(str(residual_eal * 4.0)),
        baseline_eal_mean=Decimal(str(baseline_eal)),
        baseline_eal_median=Decimal(str(baseline_eal * 0.9)),
        baseline_p95=Decimal(str(baseline_eal * 2.5)),
        baseline_p99=Decimal(str(baseline_eal * 4.0)),
        engine_version="0.1.0",
        git_commit_sha="a1b2c3d4e5f6a7b8c9d0e1f2a3b4c5d6e7f8a9b0",
        contract_version="1.0",
        input_state_fingerprint="e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855",
    )
    db.add(run)
    db.flush()

    # Add 2 scenario results
    rm1, rm2 = risk_models[0], risk_models[1]
    res1 = SimulationScenarioResult(
        id=uuid.uuid4(),
        simulation_run_id=run.id,
        risk_model_id=rm1.id,
        mean=Decimal("25000000"),
        median=Decimal("22000000"),
        p95=Decimal("60000000"),
        p99=Decimal("95000000"),
        baseline_mean=Decimal("70000000"),
        baseline_median=Decimal("63000000"),
        baseline_p95=Decimal("150000000"),
        baseline_p99=Decimal("240000000"),
        contribution_pct=Decimal("0.60"),
    )
    res2 = SimulationScenarioResult(
        id=uuid.uuid4(),
        simulation_run_id=run.id,
        risk_model_id=rm2.id,
        mean=Decimal("20000000"),
        median=Decimal("18000000"),
        p95=Decimal("50000000"),
        p99=Decimal("85000000"),
        baseline_mean=Decimal("50000000"),
        baseline_median=Decimal("45000000"),
        baseline_p95=Decimal("100000000"),
        baseline_p99=Decimal("160000000"),
        contribution_pct=Decimal("0.40"),
    )
    db.add(res1)
    db.add(res2)
    db.flush()
    return run


def _seed_investment(
    db: Session,
    assessment: Assessment,
    user: User,
    name: str = "Endpoint Protection Licence",
    amount: float = 25_000_000.0,
    currency: str = "NGN",
) -> SecurityInvestment:
    inv = SecurityInvestment(
        id=uuid.uuid4(),
        assessment_id=assessment.id,
        name=name,
        category="product_licence",
        cost_type="OPEX",
        amount=Decimal(str(amount)),
        currency=currency,
        period_start=date(2026, 1, 1),
        period_end=date(2027, 1, 1),
        is_reference_cost=False,
        created_by=user.id,
    )
    db.add(inv)
    db.flush()
    return inv


def _seed_review(
    db: Session,
    assessment: Assessment,
    reviewer: User,
    notes: str = "TOP SECRET REVIEW NOTES - MUST NOT LEAK",
) -> CalibrationReview:
    review = CalibrationReview(
        id=uuid.uuid4(),
        assessment_id=assessment.id,
        reviewed_by=reviewer.id,
        status="approved",
        reviewed_at=datetime.now(timezone.utc),
        notes=notes,
    )
    db.add(review)
    db.flush()
    return review


# =========================================================================
# Security, RBAC & Tenant Boundary Tests
# =========================================================================

def test_export_unauthenticated_rejected(client: TestClient, db: Session):
    org = _make_org(db)
    user, _ = _make_user(db, org)
    assessment = _make_assessment(db, org, user)

    res = client.get(f"/api/assessments/{assessment.id}/export")
    assert res.status_code == 401


def test_export_cross_tenant_rejected(client: TestClient, db: Session):
    org_a = _make_org(db, "Org A")
    org_b = _make_org(db, "Org B")
    user_a, _ = _make_user(db, org_a)
    user_b, token_b = _make_user(db, org_b)

    assessment = _make_assessment(db, org_a, user_a)

    # User B belongs to Org B, tries to access Org A's assessment export
    res = client.get(
        f"/api/assessments/{assessment.id}/export",
        headers={"Authorization": f"Bearer {token_b}"},
    )
    assert res.status_code == 403
    assert "Not a member" in res.json()["detail"]


def test_export_assessment_not_found(client: TestClient, db: Session):
    org = _make_org(db)
    _, token = _make_user(db, org)
    random_id = uuid.uuid4()

    res = client.get(
        f"/api/assessments/{random_id}/export",
        headers={"Authorization": f"Bearer {token}"},
    )
    assert res.status_code == 404
    assert "Assessment not found" in res.json()["detail"]


def test_export_invalid_format_returns_400(client: TestClient, db: Session):
    org = _make_org(db)
    user, token = _make_user(db, org)
    assessment = _make_assessment(db, org, user)

    for bad_format in ["xml", "yaml", "pdf", "docx", "invalid"]:
        res = client.get(
            f"/api/assessments/{assessment.id}/export?format={bad_format}",
            headers={"Authorization": f"Bearer {token}"},
        )
        assert res.status_code == 400
        assert "Unsupported export format" in res.json()["detail"]


@pytest.mark.parametrize("role", [Role.ADMINISTRATOR, Role.CISO, Role.RISK_ANALYST, Role.EXECUTIVE])
def test_export_all_four_roles_succeed(client: TestClient, db: Session, role: Role):
    org = _make_org(db, f"Role Org {role.value}")
    user, token = _make_user(db, org, role=role)
    assessment = _make_assessment(db, org, user)

    res = client.get(
        f"/api/assessments/{assessment.id}/export?format=json",
        headers={"Authorization": f"Bearer {token}"},
    )
    assert res.status_code == 200, res.text


# =========================================================================
# JSON Export Tests: Structure, Provenance & Reconciliation
# =========================================================================

def test_export_json_envelope_structure_and_provenance(client: TestClient, db: Session):
    org = _make_org(db)
    user, token = _make_user(db, org)
    assessment = _make_assessment(db, org, user)
    _seed_simulation_with_scenarios(db, assessment)
    _seed_investment(db, assessment, user)
    _seed_review(db, assessment, user)

    res = client.get(
        f"/api/assessments/{assessment.id}/export?format=json",
        headers={"Authorization": f"Bearer {token}"},
    )
    assert res.status_code == 200
    data = res.json()

    # Top-level keys
    assert data["export_version"] == "1.0"
    assert "exported_at" in data
    assert "assessment" in data
    assert "simulation" in data
    assert "programme_value" in data
    assert "scenarios" in data
    assert "investments" in data
    assert "provenance" in data

    # Assessment context
    asmt = data["assessment"]
    assert asmt["id"] == str(assessment.id)
    assert asmt["organisation_name"] == org.name
    assert asmt["status"] == "approved"
    assert asmt["annual_cyber_budget"] == 500_000_000.0
    assert asmt["reviewed_by_name"] == "Export Test User"
    assert asmt["reviewed_at"] is not None

    # Cryptographic Provenance (QUAN-71)
    prov = data["provenance"]
    assert prov["kb_version"] == REAL_KB_LABEL
    assert prov["engine_version"] == "0.1.0"
    assert prov["git_commit_sha"] == "a1b2c3d4e5f6a7b8c9d0e1f2a3b4c5d6e7f8a9b0"
    assert prov["contract_version"] == "1.0"
    assert prov["input_state_fingerprint"] == "e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855"

    # Scenarios count
    assert len(data["scenarios"]) == 2


def test_export_json_reconciles_to_authoritative_services(client: TestClient, db: Session):
    org = _make_org(db)
    user, token = _make_user(db, org)
    assessment = _make_assessment(db, org, user, annual_cyber_budget=500_000_000.0)
    sim_run = _seed_simulation_with_scenarios(db, assessment, baseline_eal=120_000_000.0, residual_eal=45_000_000.0)
    _seed_investment(db, assessment, user, amount=25_000_000.0)

    # Fetch authoritative domain values directly
    auth_sim = get_latest_simulation_run(db, assessment)
    auth_pv = compute_programme_value(db, assessment)
    auth_headroom = calculate_remaining_budget_headroom(
        annual_cyber_budget=assessment.annual_cyber_budget,
        committed_actual_spend=auth_pv.investment_summary.annualised_actual_investment,
    )

    res = client.get(
        f"/api/assessments/{assessment.id}/export?format=json",
        headers={"Authorization": f"Bearer {token}"},
    )
    assert res.status_code == 200
    export = res.json()

    # 1. Reconcile Loss Percentiles
    exp_sim = export["simulation"]
    assert exp_sim["exposure"]["baseline_eal_mean"] == auth_sim.baseline_eal_mean
    assert exp_sim["exposure"]["residual_eal_mean"] == auth_sim.eal_mean
    assert exp_sim["exposure"]["residual_p95"] == auth_sim.p95
    assert exp_sim["exposure"]["residual_p99"] == auth_sim.p99
    assert exp_sim["risk_reduction"]["realised_reduction_eal_mean"] == auth_sim.realised_reduction_eal_mean

    # 2. Reconcile Programme Value & Financial Bridge
    exp_pv = export["programme_value"]
    assert exp_pv["exposure"]["baseline_eal"] == auth_pv.baseline_exposure.eal_mean
    assert exp_pv["exposure"]["residual_eal"] == auth_pv.residual_exposure.eal_mean
    assert exp_pv["risk_reduction"]["estimated_financial_risk_reduction"] == auth_pv.risk_reduction.estimated_financial_risk_reduction
    assert exp_pv["investments"]["annualised_actual_spend"] == float(auth_pv.investment_summary.annualised_actual_investment)
    assert exp_pv["programme_value"]["modelled_net_programme_value"] == float(auth_pv.programme_value.modelled_net_programme_value)
    assert exp_pv["programme_value"]["cost_effectiveness"] == float(auth_pv.programme_value.cost_effectiveness)

    # 3. Reconcile Budget Headroom
    assert exp_pv["budget_headroom"]["annual_cyber_budget"] == 500_000_000.0
    assert exp_pv["budget_headroom"]["remaining_budget_headroom"] == float(auth_headroom)


def test_export_internal_review_notes_are_never_exposed(client: TestClient, db: Session):
    org = _make_org(db)
    user, token = _make_user(db, org)
    assessment = _make_assessment(db, org, user)
    secret_marker = "TOP_SECRET_AUDIT_DELIBERATION_DO_NOT_LEAK_374921"
    _seed_review(db, assessment, user, notes=secret_marker)

    # JSON export test
    res_json = client.get(
        f"/api/assessments/{assessment.id}/export?format=json",
        headers={"Authorization": f"Bearer {token}"},
    )
    assert res_json.status_code == 200
    json_text = res_json.text
    assert secret_marker not in json_text
    assert "notes" not in res_json.json()["assessment"]

    # CSV export test
    res_csv = client.get(
        f"/api/assessments/{assessment.id}/export?format=csv",
        headers={"Authorization": f"Bearer {token}"},
    )
    assert res_csv.status_code == 200
    assert secret_marker not in res_csv.text


# =========================================================================
# CSV Export Tests: RFC 4180 Compliance & Numerical Reconciliation
# =========================================================================

def test_export_csv_rfc4180_compliance(client: TestClient, db: Session):
    org = _make_org(db)
    user, token = _make_user(db, org)
    assessment = _make_assessment(db, org, user)
    _seed_simulation_with_scenarios(db, assessment)

    res = client.get(
        f"/api/assessments/{assessment.id}/export?format=csv",
        headers={"Authorization": f"Bearer {token}"},
    )
    assert res.status_code == 200
    assert "text/csv" in res.headers.get("content-type", "")
    assert f'attachment; filename="assessment-{assessment.id}-export.csv"' in res.headers.get("content-disposition", "")

    csv_text = res.text
    # RFC 4180 strictly requires CRLF line endings
    assert "\r\n" in csv_text

    # Parse using standard Python csv reader
    reader = csv.reader(io.StringIO(csv_text))
    rows = list(reader)
    assert len(rows) >= 3, "Expected header row + at least 2 scenario rows + total row"

    headers = rows[0]
    expected_headers = [
        "scenario_code",
        "scenario_name",
        "baseline_mean_eal",
        "baseline_p95",
        "baseline_p99",
        "residual_mean_eal",
        "residual_p95",
        "residual_p99",
        "realised_reduction_eal_mean",
        "contribution_pct",
    ]
    assert headers == expected_headers

    # Verify deterministic scenario ordering (sorted alphabetically by scenario_code)
    scenario_rows = rows[1:-1]
    scenario_codes = [r[0] for r in scenario_rows]
    assert scenario_codes == sorted(scenario_codes)

    # Verify total row at the end
    total_row = rows[-1]
    assert total_row[0] == "TOTAL"
    assert total_row[1] == "Total Portfolio"
    assert float(total_row[9]) == 100.0


def test_export_csv_authoritative_reconciliation(client: TestClient, db: Session):
    org = _make_org(db)
    user, token = _make_user(db, org)
    assessment = _make_assessment(db, org, user)
    sim = _seed_simulation_with_scenarios(db, assessment)

    auth_sim = get_latest_simulation_run(db, assessment)
    auth_scenarios = {s.risk_model_code: s for s in auth_sim.scenario_results}

    res = client.get(
        f"/api/assessments/{assessment.id}/export?format=csv",
        headers={"Authorization": f"Bearer {token}"},
    )
    assert res.status_code == 200

    reader = csv.DictReader(io.StringIO(res.text))
    rows = list(reader)

    # Check each scenario row against authoritative scenario results
    scenario_rows = [r for r in rows if r["scenario_code"] != "TOTAL"]
    for row in scenario_rows:
        code = row["scenario_code"]
        assert code in auth_scenarios
        expected = auth_scenarios[code]

        assert float(row["baseline_mean_eal"]) == expected.baseline_mean
        assert float(row["baseline_p95"]) == expected.baseline_p95
        assert float(row["baseline_p99"]) == expected.baseline_p99
        assert float(row["residual_mean_eal"]) == expected.mean
        assert float(row["residual_p95"]) == expected.p95
        assert float(row["residual_p99"]) == expected.p99
        assert float(row["realised_reduction_eal_mean"]) == expected.realised_reduction_mean
        assert float(row["contribution_pct"]) == expected.contribution_pct

    # Check TOTAL row
    total_row = [r for r in rows if r["scenario_code"] == "TOTAL"][0]
    assert float(total_row["baseline_mean_eal"]) == auth_sim.baseline_eal_mean
    assert float(total_row["residual_mean_eal"]) == auth_sim.eal_mean
    assert float(total_row["realised_reduction_eal_mean"]) == auth_sim.realised_reduction_eal_mean


# =========================================================================
# Route Aliases & Edge Case Tests
# =========================================================================

def test_export_v1_route_alias(client: TestClient, db: Session):
    org = _make_org(db)
    user, token = _make_user(db, org)
    assessment = _make_assessment(db, org, user)
    _seed_simulation_with_scenarios(db, assessment)

    # Compare JSON
    res_std_json = client.get(
        f"/api/assessments/{assessment.id}/export?format=json",
        headers={"Authorization": f"Bearer {token}"},
    )
    res_v1_json = client.get(
        f"/api/v1/assessments/{assessment.id}/export?format=json",
        headers={"Authorization": f"Bearer {token}"},
    )
    assert res_std_json.status_code == 200
    assert res_v1_json.status_code == 200
    # Both envelopes should match (excluding timestamp difference if any)
    std_data = res_std_json.json()
    v1_data = res_v1_json.json()
    assert std_data["assessment"] == v1_data["assessment"]
    assert std_data["simulation"] == v1_data["simulation"]

    # Compare CSV
    res_std_csv = client.get(
        f"/api/assessments/{assessment.id}/export?format=csv",
        headers={"Authorization": f"Bearer {token}"},
    )
    res_v1_csv = client.get(
        f"/api/v1/assessments/{assessment.id}/export?format=csv",
        headers={"Authorization": f"Bearer {token}"},
    )
    assert res_std_csv.status_code == 200
    assert res_v1_csv.status_code == 200
    assert res_std_csv.text == res_v1_csv.text


def test_export_draft_assessment_without_simulations(client: TestClient, db: Session):
    """
    Exporting an assessment that has no simulation runs yet should not crash or 500.
    It returns null/empty simulation sections and a CSV with headers only.
    """
    org = _make_org(db)
    user, token = _make_user(db, org)
    assessment = _make_assessment(db, org, user, status="draft")

    # JSON export
    res_json = client.get(
        f"/api/assessments/{assessment.id}/export?format=json",
        headers={"Authorization": f"Bearer {token}"},
    )
    assert res_json.status_code == 200
    data = res_json.json()
    assert data["assessment"]["status"] == "draft"
    assert data["simulation"] is None
    assert data["programme_value"] is None
    assert data["scenarios"] == []

    # CSV export
    res_csv = client.get(
        f"/api/assessments/{assessment.id}/export?format=csv",
        headers={"Authorization": f"Bearer {token}"},
    )
    assert res_csv.status_code == 200
    lines = [line for line in res_csv.text.split("\r\n") if line]
    assert len(lines) == 1, "Expected only header line for assessment without simulation"


# =========================================================================
# Failure Integrity & Authoritative Error Handling Tests
# =========================================================================

def test_export_fails_fast_when_programme_value_calculation_fails(client: TestClient, db: Session):
    """
    If authoritative programme value computation fails on a simulated assessment,
    the export endpoint must NOT return a partial/degraded 200 artifact.
    It must return HTTP 500 without leaking internal exception details.
    """
    from unittest.mock import patch

    org = _make_org(db)
    user, token = _make_user(db, org)
    assessment = _make_assessment(db, org, user)
    _seed_simulation_with_scenarios(db, assessment)

    secret_cause = "CRITICAL_INTERNAL_ARITHMETIC_FAILURE_XYZ123"
    with patch("app.export.compute_programme_value", side_effect=RuntimeError(secret_cause)):
        res = client.get(
            f"/api/assessments/{assessment.id}/export?format=json",
            headers={"Authorization": f"Bearer {token}"},
        )
        assert res.status_code == 500
        data = res.json()
        assert data["detail"] == "Failed to generate executive export due to an analytical calculation error."
        assert secret_cause not in res.text


def test_export_fails_fast_when_control_contribution_fails(client: TestClient, db: Session):
    """
    If authoritative control contribution computation fails on a simulated assessment,
    the export endpoint must return HTTP 500 without leaking internal details.
    """
    from unittest.mock import patch

    org = _make_org(db)
    user, token = _make_user(db, org)
    assessment = _make_assessment(db, org, user)
    _seed_simulation_with_scenarios(db, assessment)

    secret_cause = "MATRIX_SINGULARITY_IN_LEAVE_ONE_OUT_ABC789"
    with patch("app.export.compute_control_contribution", side_effect=ValueError(secret_cause)):
        res = client.get(
            f"/api/assessments/{assessment.id}/export?format=json",
            headers={"Authorization": f"Bearer {token}"},
        )
        assert res.status_code == 500
        data = res.json()
        assert data["detail"] == "Failed to generate executive export due to an analytical calculation error."
        assert secret_cause not in res.text
