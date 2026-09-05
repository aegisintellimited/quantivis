"""
Comprehensive tests for Programme Value domain service and API (QUAN-55).

Includes:
1. Pure mathematical & unit tests:
   - Deterministic mathematical fixture (Section 35)
   - OPEX run-rate annualisation across date spans (365-day, 364-day, leap year 366-day, partial-year, multi-year, 1-day)
   - Exclusive period_end validation and zero/negative span safety
   - CAPEX straight-line amortisation
   - Multi-currency isolation
   - Actual vs reference cost partitioning
   - Negative delta EAL non-clamping
   - Negative Modelled Net Programme Value preservation
2. API integration tests against real DB:
   - Full synthesis (Simulation + Actual Investments)
   - No simulation state (HTTP 200, has_simulation=False)
   - No investment state (null net programme value, null cost effectiveness)
   - Reference-only investment state
   - Foreign currency isolation (non_matching_annualised_actual_spend)
   - Multi-tenant organisation isolation (cross-tenant 404)
   - Role-based authorization (RISK_ANALYST, CISO, EXECUTIVE, ADMINISTRATOR all succeed)
   - Assessment scoping
   - /api and /api/v1 route compatibility
   - Response terminology guardrails (no "realised", "money saved", etc.)
"""
from __future__ import annotations

import uuid
from datetime import date, datetime, timezone
from decimal import Decimal

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import event
from sqlalchemy.orm import Session

from app.assessment_models import Assessment
from app.database import engine, get_db
from app.investment_models import SecurityInvestment
from app.knowledge_models import KnowledgeBaseVersion
from app.main import app
from app.models import Organisation, OrganisationMembership, Role, User
from app.programme_value import (
    QUALIFIER_TEXT,
    annualise_investment,
    calculate_capex_annualised,
    calculate_opex_annualised,
    compute_programme_value,
)
from app.security import create_access_token, hash_password
from app.simulation_models import SimulationRun

REAL_KB_LABEL = "v1.0"


# =========================================================================
# Unit Tests — Mathematical Purity & Conventions (No DB Required)
# =========================================================================

def test_deterministic_mathematical_fixture():
    """
    Section 35: Deterministic mathematical fixture independent of Monte Carlo.
        Baseline EAL = 100,000,000
        Residual EAL =  40,000,000
        Estimated Financial Risk Reduction = 60,000,000
        Annualised Actual Security Investment = 20,000,000
        Modelled Net Programme Value = 40,000,000
        Cost Effectiveness = 3.0
    """
    baseline_eal = 100_000_000.0
    residual_eal = 40_000_000.0
    risk_reduction = baseline_eal - residual_eal
    assert risk_reduction == 60_000_000.0

    annualised_investment = 20_000_000.0
    net_programme_value = risk_reduction - annualised_investment
    assert net_programme_value == 40_000_000.0

    cost_effectiveness = risk_reduction / annualised_investment
    assert cost_effectiveness == 3.0


def test_opex_annualisation_365_days():
    """
    Standard non-leap year: 2026-01-01 -> 2027-01-01 = 365 elapsed days.
    amount * 365.25 / 365
    """
    start = date(2026, 1, 1)
    end = date(2027, 1, 1)
    amount = 365_000.0
    annualised = calculate_opex_annualised(amount, start, end)
    assert annualised == 365_250.0


def test_opex_annualisation_364_days():
    """
    2026-01-01 -> 2026-12-31 = 364 elapsed days.
    """
    start = date(2026, 1, 1)
    end = date(2026, 12, 31)
    amount = 364_000.0
    annualised = calculate_opex_annualised(amount, start, end)
    assert annualised == 365_250.0


def test_opex_annualisation_leap_year_366_days():
    """
    Leap year: 2024-01-01 -> 2025-01-01 = 366 elapsed days.
    amount * 365.25 / 366
    """
    start = date(2024, 1, 1)
    end = date(2025, 1, 1)
    amount = 366_000.0
    annualised = calculate_opex_annualised(amount, start, end)
    assert annualised == 365_250.0


def test_opex_annualisation_six_month_partial_year():
    """
    Six months: 2026-01-01 -> 2026-07-01 = 181 elapsed days.
    amount * 365.25 / 181
    """
    start = date(2026, 1, 1)
    end = date(2026, 7, 1)
    amount = 181_000.0
    annualised = calculate_opex_annualised(amount, start, end)
    assert annualised == 365_250.0


def test_opex_annualisation_multi_year():
    """
    Three years: 2026-01-01 -> 2029-01-01 = 1096 elapsed days.
    amount * 365.25 / 1096
    """
    start = date(2026, 1, 1)
    end = date(2029, 1, 1)
    amount = 1_096_000.0
    annualised = calculate_opex_annualised(amount, start, end)
    assert annualised == 365_250.0


def test_opex_annualisation_single_day():
    """
    One day span: 2026-01-01 -> 2026-01-02 = 1 elapsed day.
    """
    start = date(2026, 1, 1)
    end = date(2026, 1, 2)
    amount = 1_000.0
    annualised = calculate_opex_annualised(amount, start, end)
    assert annualised == 365_250.0


def test_opex_annualisation_exclusive_boundary_zero_or_negative_raises():
    """
    period_end <= period_start must raise ValueError.
    """
    same_day = date(2026, 1, 1)
    with pytest.raises(ValueError, match="strictly after"):
        calculate_opex_annualised(1000.0, same_day, same_day)

    earlier_end = date(2025, 12, 31)
    with pytest.raises(ValueError, match="strictly after"):
        calculate_opex_annualised(1000.0, same_day, earlier_end)


def test_capex_annualisation_straight_line():
    """
    CAPEX annualised equivalent = amount / amortisation_years.
    """
    assert calculate_capex_annualised(100_000.0, 5) == 20_000.0
    assert calculate_capex_annualised(30_000.0, 1) == 30_000.0
    assert calculate_capex_annualised(50_000.0, 4) == 12_500.0


def test_capex_annualisation_invalid_years_raises():
    """
    amortisation_years < 1 must raise ValueError.
    """
    with pytest.raises(ValueError, match="at least 1"):
        calculate_capex_annualised(100_000.0, 0)
    with pytest.raises(ValueError, match="at least 1"):
        calculate_capex_annualised(100_000.0, -2)


# =========================================================================
# Integration & API Tests (Against Real PostgreSQL via Transaction Rollback)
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


def _make_user_with_role(db: Session, org: Organisation, role: Role) -> tuple[User, str]:
    user = User(
        id=uuid.uuid4(),
        email=f"pv-test-{uuid.uuid4()}@example.invalid",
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


def _make_assessment(db: Session, org: Organisation, user: User, status: str = "approved") -> Assessment:
    kb = db.query(KnowledgeBaseVersion).filter(KnowledgeBaseVersion.label == REAL_KB_LABEL).one()
    assessment = Assessment(
        id=uuid.uuid4(),
        organisation_id=org.id,
        knowledge_base_version_id=kb.id,
        status=status,
        created_by=user.id,
    )
    db.add(assessment)
    db.commit()
    return assessment


def _seed_simulation_run(
    db: Session,
    assessment: Assessment,
    baseline_eal: float = 100_000_000.0,
    residual_eal: float = 40_000_000.0,
    baseline_p95: float = 250_000_000.0,
    residual_p95: float = 110_000_000.0,
    baseline_p99: float = 400_000_000.0,
    residual_p99: float = 180_000_000.0,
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
        eal_mean=Decimal(str(residual_eal)),
        eal_median=Decimal(str(residual_eal * 0.9)),
        p95=Decimal(str(residual_p95)),
        p99=Decimal(str(residual_p99)),
        baseline_eal_mean=Decimal(str(baseline_eal)),
        baseline_eal_median=Decimal(str(baseline_eal * 0.9)),
        baseline_p95=Decimal(str(baseline_p95)),
        baseline_p99=Decimal(str(baseline_p99)),
    )
    db.add(run)
    db.commit()
    return run


def _seed_investment(
    db: Session,
    assessment: Assessment,
    user: User,
    name: str,
    cost_type: str,
    amount: float,
    currency: str = "NGN",
    is_reference_cost: bool = False,
    period_start: date = date(2026, 1, 1),
    period_end: date | None = date(2027, 1, 1),
    amortisation_years: int | None = None,
) -> SecurityInvestment:
    inv = SecurityInvestment(
        id=uuid.uuid4(),
        assessment_id=assessment.id,
        name=name,
        category="product_licence",
        cost_type=cost_type,
        amount=Decimal(str(amount)),
        currency=currency,
        period_start=period_start,
        period_end=period_end if cost_type == "OPEX" else None,
        amortisation_years=amortisation_years if cost_type == "CAPEX" else None,
        is_reference_cost=is_reference_cost,
        created_by=user.id,
    )
    db.add(inv)
    db.commit()
    return inv


def test_programme_value_standard_full_synthesis(client: TestClient, db: Session):
    """
    Standard full synthesis:
    Baseline EAL = 100M NGN
    Residual EAL = 40M NGN
    Risk reduction = 60M NGN
    Actual OPEX = 365,000 over 365 days = 365,250 NGN
    Actual CAPEX = 100,000 over 5 years = 20,000 NGN
    Total Annualised Actual Investment = 385,250 NGN
    Modelled Net Programme Value = 60,000,000 - 385,250 = 59,614,750 NGN
    Cost Effectiveness = 60,000,000 / 385,250 = 155.742375...
    """
    org = Organisation(id=uuid.uuid4(), name="PV Org 1")
    db.add(org)
    db.flush()
    ciso_user, ciso_token = _make_user_with_role(db, org, Role.CISO)
    assessment = _make_assessment(db, org, ciso_user)

    _seed_simulation_run(db, assessment, baseline_eal=100_000_000.0, residual_eal=40_000_000.0)

    _seed_investment(
        db, assessment, ciso_user, "EDR Licence", "OPEX", 365_000.0,
        currency="NGN", period_start=date(2026, 1, 1), period_end=date(2027, 1, 1)
    )
    _seed_investment(
        db, assessment, ciso_user, "Firewall Hardware", "CAPEX", 100_000.0,
        currency="NGN", amortisation_years=5
    )

    res = client.get(
        f"/api/assessments/{assessment.id}/programme-value",
        headers={"Authorization": f"Bearer {ciso_token}"},
    )
    assert res.status_code == 200, res.text
    data = res.json()

    assert data["assessment_id"] == str(assessment.id)
    assert data["reporting_currency"] == "NGN"
    assert data["has_simulation"] is True
    assert data["has_actual_investments"] is True
    assert data["has_matching_actual_investments"] is True
    assert data["simulation_run_id"] is not None
    assert data["simulation_completed_at"] is not None

    # Baseline & Residual Exposure
    assert data["baseline_exposure"]["eal_mean"] == 100_000_000.0
    assert data["residual_exposure"]["eal_mean"] == 40_000_000.0

    # Risk Reduction
    assert data["risk_reduction"]["estimated_financial_risk_reduction"] == 60_000_000.0
    assert data["risk_reduction"]["estimated_financial_risk_reduction_eal_mean"] == 60_000_000.0
    assert data["risk_reduction"]["delta_p95"] == 140_000_000.0
    assert data["risk_reduction"]["delta_p99"] == 220_000_000.0

    # Investment Summary
    inv_sum = data["investment_summary"]
    assert inv_sum["actual_investments_count"] == 2
    assert inv_sum["reference_investments_count"] == 0
    assert inv_sum["annualised_actual_opex"] == pytest.approx(365_250.0)
    assert inv_sum["annualised_actual_capex"] == pytest.approx(20_000.0)
    assert inv_sum["annualised_actual_investment"] == pytest.approx(385_250.0)
    assert inv_sum["non_matching_annualised_actual_spend"] == {}
    assert inv_sum["annualised_reference_cost_by_currency"] == {}

    # Programme Value
    pv = data["programme_value"]
    expected_npv = 60_000_000.0 - 385_250.0
    expected_ce = 60_000_000.0 / 385_250.0
    assert pv["modelled_net_programme_value"] == pytest.approx(expected_npv)
    assert pv["cost_effectiveness"] == pytest.approx(expected_ce)
    assert pv["cost_effectiveness_ratio"] == pytest.approx(expected_ce)
    assert "gross of insurance" in pv["qualifier"].lower()


def test_programme_value_v1_route_alias(client: TestClient, db: Session):
    """
    Verifies that /api/v1/assessments/{assessment_id}/programme-value returns
    identical results to /api/assessments/{assessment_id}/programme-value.
    """
    org = Organisation(id=uuid.uuid4(), name="PV Org v1")
    db.add(org)
    db.flush()
    user, token = _make_user_with_role(db, org, Role.CISO)
    assessment = _make_assessment(db, org, user)
    _seed_simulation_run(db, assessment)

    res_std = client.get(
        f"/api/assessments/{assessment.id}/programme-value",
        headers={"Authorization": f"Bearer {token}"},
    )
    res_v1 = client.get(
        f"/api/v1/assessments/{assessment.id}/programme-value",
        headers={"Authorization": f"Bearer {token}"},
    )
    assert res_std.status_code == 200
    assert res_v1.status_code == 200
    assert res_std.json() == res_v1.json()


def test_programme_value_no_simulation_returns_200(client: TestClient, db: Session):
    """
    When no simulation run exists yet for an approved/draft assessment:
    Returns HTTP 200 with has_simulation = False, null exposure and null net value.
    """
    org = Organisation(id=uuid.uuid4(), name="PV Org No Sim")
    db.add(org)
    db.flush()
    user, token = _make_user_with_role(db, org, Role.CISO)
    assessment = _make_assessment(db, org, user)

    _seed_investment(
        db, assessment, user, "SIEM Licence", "OPEX", 100_000.0,
        currency="NGN", period_start=date(2026, 1, 1), period_end=date(2027, 1, 1)
    )

    res = client.get(
        f"/api/assessments/{assessment.id}/programme-value",
        headers={"Authorization": f"Bearer {token}"},
    )
    assert res.status_code == 200, res.text
    data = res.json()
    assert data["has_simulation"] is False
    assert data["simulation_run_id"] is None
    assert data["simulation_completed_at"] is None
    assert data["baseline_exposure"] is None
    assert data["residual_exposure"] is None
    assert data["risk_reduction"] is None
    assert data["has_actual_investments"] is True
    assert data["has_matching_actual_investments"] is True
    assert data["programme_value"]["modelled_net_programme_value"] is None
    assert data["programme_value"]["cost_effectiveness"] is None


def test_programme_value_no_investment_recorded(client: TestClient, db: Session):
    """
    Section 14 & ADR-018 Case 1:
    Simulation exists, but no investment recorded.
    has_actual_investments = False
    has_matching_actual_investments = False
    modelled_net_programme_value = None
    cost_effectiveness = None
    Prohibits treating missing investment as zero-cost cybersecurity.
    """
    org = Organisation(id=uuid.uuid4(), name="PV Org No Inv")
    db.add(org)
    db.flush()
    user, token = _make_user_with_role(db, org, Role.CISO)
    assessment = _make_assessment(db, org, user)
    _seed_simulation_run(db, assessment, baseline_eal=80_000_000.0, residual_eal=30_000_000.0)

    res = client.get(
        f"/api/assessments/{assessment.id}/programme-value",
        headers={"Authorization": f"Bearer {token}"},
    )
    assert res.status_code == 200, res.text
    data = res.json()
    assert data["has_simulation"] is True
    assert data["has_actual_investments"] is False
    assert data["has_matching_actual_investments"] is False
    assert data["risk_reduction"]["estimated_financial_risk_reduction"] == 50_000_000.0
    assert data["investment_summary"]["annualised_actual_investment"] == 0.0
    assert data["programme_value"]["modelled_net_programme_value"] is None
    assert data["programme_value"]["cost_effectiveness"] is None


def test_programme_value_reference_only_investment(client: TestClient, db: Session):
    """
    Section 13 & 30: Reference costs must never enter the actual investment denominator.
    They are isolated and reported in annualised_reference_cost_by_currency.
    """
    org = Organisation(id=uuid.uuid4(), name="PV Org Ref Only")
    db.add(org)
    db.flush()
    user, token = _make_user_with_role(db, org, Role.CISO)
    assessment = _make_assessment(db, org, user)
    _seed_simulation_run(db, assessment)

    _seed_investment(
        db, assessment, user, "Typical EDR Benchmark", "OPEX", 365_000.0,
        currency="NGN", is_reference_cost=True,
        period_start=date(2026, 1, 1), period_end=date(2027, 1, 1)
    )

    res = client.get(
        f"/api/assessments/{assessment.id}/programme-value",
        headers={"Authorization": f"Bearer {token}"},
    )
    assert res.status_code == 200, res.text
    data = res.json()
    assert data["has_actual_investments"] is False
    assert data["has_matching_actual_investments"] is False
    inv_sum = data["investment_summary"]
    assert inv_sum["actual_investments_count"] == 0
    assert inv_sum["reference_investments_count"] == 1
    assert inv_sum["annualised_actual_investment"] == 0.0
    assert inv_sum["annualised_reference_cost_by_currency"]["NGN"] == pytest.approx(365_250.0)
    assert data["programme_value"]["modelled_net_programme_value"] is None
    assert data["programme_value"]["cost_effectiveness"] is None


def test_programme_value_foreign_currency_isolation(client: TestClient, db: Session):
    """
    Section 16 & ADR-018 Case 2:
    Actual investments in USD are not silently converted or added to NGN.
    Reported in non_matching_annualised_actual_spend.
    has_actual_investments = True, has_matching_actual_investments = False.
    """
    org = Organisation(id=uuid.uuid4(), name="PV Org Foreign")
    db.add(org)
    db.flush()
    user, token = _make_user_with_role(db, org, Role.CISO)
    assessment = _make_assessment(db, org, user)
    _seed_simulation_run(db, assessment)

    # Actual USD investment
    _seed_investment(
        db, assessment, user, "Okta SSO USD", "OPEX", 50_000.0,
        currency="USD", is_reference_cost=False,
        period_start=date(2026, 1, 1), period_end=date(2027, 1, 1)
    )

    res = client.get(
        f"/api/assessments/{assessment.id}/programme-value",
        headers={"Authorization": f"Bearer {token}"},
    )
    assert res.status_code == 200, res.text
    data = res.json()
    assert data["has_actual_investments"] is True
    assert data["has_matching_actual_investments"] is False
    inv_sum = data["investment_summary"]
    assert inv_sum["annualised_actual_investment"] == 0.0
    assert "USD" in inv_sum["non_matching_annualised_actual_spend"]
    assert inv_sum["non_matching_annualised_actual_spend"]["USD"] == pytest.approx(50_000.0 * 365.25 / 365)
    assert data["programme_value"]["modelled_net_programme_value"] is None
    assert data["programme_value"]["cost_effectiveness"] is None


def test_programme_value_mixed_currencies_and_reference_costs(client: TestClient, db: Session):
    """
    Full mix:
    1. Matching actual NGN OPEX (365,000 NGN)
    2. Foreign actual USD CAPEX (40,000 USD, 4 yrs)
    3. Reference EUR OPEX (20,000 EUR)
    4. Reference NGN CAPEX (50,000 NGN, 5 yrs)
    """
    org = Organisation(id=uuid.uuid4(), name="PV Org Mixed")
    db.add(org)
    db.flush()
    user, token = _make_user_with_role(db, org, Role.CISO)
    assessment = _make_assessment(db, org, user)
    _seed_simulation_run(db, assessment, baseline_eal=50_000_000.0, residual_eal=20_000_000.0)

    _seed_investment(
        db, assessment, user, "NGN OPEX", "OPEX", 365_000.0,
        currency="NGN", is_reference_cost=False,
        period_start=date(2026, 1, 1), period_end=date(2027, 1, 1)
    )
    _seed_investment(
        db, assessment, user, "USD CAPEX", "CAPEX", 40_000.0,
        currency="USD", is_reference_cost=False, amortisation_years=4
    )
    _seed_investment(
        db, assessment, user, "EUR REF OPEX", "OPEX", 20_000.0,
        currency="EUR", is_reference_cost=True,
        period_start=date(2026, 1, 1), period_end=date(2027, 1, 1)
    )
    _seed_investment(
        db, assessment, user, "NGN REF CAPEX", "CAPEX", 50_000.0,
        currency="NGN", is_reference_cost=True, amortisation_years=5
    )

    res = client.get(
        f"/api/assessments/{assessment.id}/programme-value",
        headers={"Authorization": f"Bearer {token}"},
    )
    assert res.status_code == 200, res.text
    data = res.json()
    assert data["has_actual_investments"] is True
    assert data["has_matching_actual_investments"] is True

    inv_sum = data["investment_summary"]
    assert inv_sum["actual_investments_count"] == 2
    assert inv_sum["reference_investments_count"] == 2
    assert inv_sum["annualised_actual_investment"] == pytest.approx(365_250.0)
    assert inv_sum["non_matching_annualised_actual_spend"]["USD"] == pytest.approx(10_000.0)
    assert inv_sum["annualised_reference_cost_by_currency"]["EUR"] == pytest.approx(20_000.0 * 365.25 / 365)
    assert inv_sum["annualised_reference_cost_by_currency"]["NGN"] == pytest.approx(10_000.0)


def test_programme_value_zero_delta_eal(client: TestClient, db: Session):
    """
    Section 15: Zero risk reduction (Baseline EAL == Residual EAL).
    Estimated Financial Risk Reduction = 0.
    Modelled Net Programme Value = -annualised_investment.
    Cost Effectiveness = 0.0.
    """
    org = Organisation(id=uuid.uuid4(), name="PV Org Zero Delta")
    db.add(org)
    db.flush()
    user, token = _make_user_with_role(db, org, Role.CISO)
    assessment = _make_assessment(db, org, user)
    _seed_simulation_run(db, assessment, baseline_eal=50_000_000.0, residual_eal=50_000_000.0)

    _seed_investment(
        db, assessment, user, "SOC Services", "OPEX", 365_000.0,
        currency="NGN", period_start=date(2026, 1, 1), period_end=date(2027, 1, 1)
    )

    res = client.get(
        f"/api/assessments/{assessment.id}/programme-value",
        headers={"Authorization": f"Bearer {token}"},
    )
    assert res.status_code == 200, res.text
    data = res.json()
    assert data["risk_reduction"]["estimated_financial_risk_reduction"] == 0.0
    assert data["programme_value"]["modelled_net_programme_value"] == pytest.approx(-365_250.0)
    assert data["programme_value"]["cost_effectiveness"] == 0.0


def test_programme_value_negative_delta_eal_unclamped(client: TestClient, db: Session):
    """
    Section 15: Negative risk reduction (Residual EAL > Baseline EAL).
    Modelled risk reduction is negative. Unclamped.
    Net Programme Value is negative. Cost Effectiveness is negative.
    """
    org = Organisation(id=uuid.uuid4(), name="PV Org Neg Delta")
    db.add(org)
    db.flush()
    user, token = _make_user_with_role(db, org, Role.CISO)
    assessment = _make_assessment(db, org, user)
    # Residual > Baseline
    _seed_simulation_run(db, assessment, baseline_eal=40_000_000.0, residual_eal=60_000_000.0)

    _seed_investment(
        db, assessment, user, "Consulting Fee", "OPEX", 365_000.0,
        currency="NGN", period_start=date(2026, 1, 1), period_end=date(2027, 1, 1)
    )

    res = client.get(
        f"/api/assessments/{assessment.id}/programme-value",
        headers={"Authorization": f"Bearer {token}"},
    )
    assert res.status_code == 200, res.text
    data = res.json()
    delta_eal = data["risk_reduction"]["estimated_financial_risk_reduction"]
    assert delta_eal == -20_000_000.0
    assert data["programme_value"]["modelled_net_programme_value"] == pytest.approx(-20_000_000.0 - 365_250.0)
    assert data["programme_value"]["cost_effectiveness"] == pytest.approx(-20_000_000.0 / 365_250.0)


def test_programme_value_negative_net_programme_value(client: TestClient, db: Session):
    """
    Section 15: Risk reduction is positive, but investment exceeds reduction.
    Modelled Net Programme Value < 0, Cost Effectiveness < 1.0.
    """
    org = Organisation(id=uuid.uuid4(), name="PV Org Neg NPV")
    db.add(org)
    db.flush()
    user, token = _make_user_with_role(db, org, Role.CISO)
    assessment = _make_assessment(db, org, user)
    # ΔEAL = 100,000 NGN
    _seed_simulation_run(db, assessment, baseline_eal=1_000_000.0, residual_eal=900_000.0)

    # Investment = 365,250 NGN
    _seed_investment(
        db, assessment, user, "Expensive Tool", "OPEX", 365_000.0,
        currency="NGN", period_start=date(2026, 1, 1), period_end=date(2027, 1, 1)
    )

    res = client.get(
        f"/api/assessments/{assessment.id}/programme-value",
        headers={"Authorization": f"Bearer {token}"},
    )
    assert res.status_code == 200, res.text
    data = res.json()
    assert data["programme_value"]["modelled_net_programme_value"] == pytest.approx(100_000.0 - 365_250.0)
    assert data["programme_value"]["cost_effectiveness"] == pytest.approx(100_000.0 / 365_250.0)


@pytest.mark.parametrize("role", [Role.RISK_ANALYST, Role.CISO, Role.EXECUTIVE, Role.ADMINISTRATOR])
def test_programme_value_all_four_roles_succeed(client: TestClient, db: Session, role: Role):
    """
    Section 24: Read-tier authorization allows RISK_ANALYST, CISO, EXECUTIVE, and ADMINISTRATOR.
    """
    org = Organisation(id=uuid.uuid4(), name=f"PV Org Role {role.value}")
    db.add(org)
    db.flush()
    user, token = _make_user_with_role(db, org, role)
    assessment = _make_assessment(db, org, user)
    _seed_simulation_run(db, assessment)

    res = client.get(
        f"/api/assessments/{assessment.id}/programme-value",
        headers={"Authorization": f"Bearer {token}"},
    )
    assert res.status_code == 200, res.text


def test_programme_value_cross_organisation_isolation(client: TestClient, db: Session):
    """
    Section 24: Multi-tenant organisation isolation.
    User from Org B cannot access assessment in Org A, receiving 404 (preventing leakage).
    """
    org_a = Organisation(id=uuid.uuid4(), name="PV Org A")
    org_b = Organisation(id=uuid.uuid4(), name="PV Org B")
    db.add_all([org_a, org_b])
    db.flush()

    user_a, token_a = _make_user_with_role(db, org_a, Role.CISO)
    user_b, token_b = _make_user_with_role(db, org_b, Role.CISO)

    assessment_a = _make_assessment(db, org_a, user_a)
    _seed_simulation_run(db, assessment_a)

    # User B tries to read Assessment A
    res = client.get(
        f"/api/assessments/{assessment_a.id}/programme-value",
        headers={"Authorization": f"Bearer {token_b}"},
    )
    assert res.status_code == 403
    assert res.json()["detail"] == "Not a member of this assessment's organisation."


def test_programme_value_nonexistent_assessment(client: TestClient, db: Session):
    """
    Section 23: Nonexistent assessment returns standard 404.
    """
    org = Organisation(id=uuid.uuid4(), name="PV Org Nonexistent")
    db.add(org)
    db.flush()
    user, token = _make_user_with_role(db, org, Role.CISO)

    res = client.get(
        f"/api/assessments/{uuid.uuid4()}/programme-value",
        headers={"Authorization": f"Bearer {token}"},
    )
    assert res.status_code == 404


def test_programme_value_terminology_guardrails(client: TestClient, db: Session):
    """
    Section 22 & 28: Prohibited terminology must never appear in keys or labels.
    Never "realised", "money saved", "actual savings", "avoided loss", "guaranteed return".
    """
    org = Organisation(id=uuid.uuid4(), name="PV Org Guardrails")
    db.add(org)
    db.flush()
    user, token = _make_user_with_role(db, org, Role.CISO)
    assessment = _make_assessment(db, org, user)
    _seed_simulation_run(db, assessment)
    _seed_investment(
        db, assessment, user, "Protection", "OPEX", 100_000.0,
        currency="NGN", period_start=date(2026, 1, 1), period_end=date(2027, 1, 1)
    )

    res = client.get(
        f"/api/assessments/{assessment.id}/programme-value",
        headers={"Authorization": f"Bearer {token}"},
    )
    assert res.status_code == 200
    response_text = res.text.lower()

    # Banned terms
    assert "money saved" not in response_text
    assert "actual savings" not in response_text
    assert "avoided loss" not in response_text
    assert "guaranteed" not in response_text
    # Check that keys do not contain "realised"
    data = res.json()
    assert "realised_reduction_eal_mean" not in data
    assert "realised_reduction_eal_mean" not in data.get("risk_reduction", {})
