"""
QUAN-64: Investment Analysis Decision Synthesis & Budget Headroom Test Suite.

Comprehensive test suite verifying:
1. Pure Decision Synthesis & Financial Mathematics (Slice 64.1):
   - ΔEAL, ΔP95, ΔP99 identities and negative non-clamping
   - Net Benefit identity and negative non-clamping
   - Cost Effectiveness identity and zero-cost None handling
   - Breakeven / Maximum Justifiable Expenditure identity
   - Budget Headroom identities (surplus, deficit, negative preservation)
   - NULL annual_cyber_budget handling
   - Reference cost exclusion from committed actual spend
2. Upstream QUAN-62 + QUAN-63 Orchestration (Slice 64.2):
   - Single-control screening
   - Multi-control portfolio evaluation
   - Portfolio non-additivity (strictly ONE simulation run, no sum of deltas)
   - DECISION_STRICT mode incomplete cost handling (raises IncompleteCostDenominatorError)
   - DIAGNOSTIC mode incomplete cost handling (decision_ready=False with diagnostics)
   - Deterministic repeatability (seed=42) and LRU cache hits
   - Control downgrade negative delta handling
3. Budget Headroom & Actual Spend Integration (Slice 64.3):
   - Committed actual spend calculation (OPEX + CAPEX annualised)
   - Reference costs strictly excluded
   - Foreign currency actual & prospective isolation (no silent FX)
   - Remaining headroom and prospective surplus/deficit calculation
4. REST API, Security, & Review Gate (Slice 64.4):
   - Authentication required (401)
   - Multi-tenant boundary enforcement (cross-tenant 403)
   - Four authorized roles (RISK_ANALYST, CISO, EXECUTIVE, ADMINISTRATOR all succeed)
   - Review Gate enforcement (draft/unapproved returns HTTP 400)
   - DECISION_STRICT incomplete cost returns HTTP 422 with structured diagnostics
   - DIAGNOSTIC incomplete cost returns HTTP 200 with decision_ready=False
   - Canonical /api and /api/v1 route parity
   - Transient What-If execution: zero DB mutations
   - Performance latency verification (cold vs warm evaluation)

Executes strictly against aeg8_test with ADR-017 savepoint rollback isolation.
"""
from __future__ import annotations

import time
import uuid
from datetime import date
from decimal import Decimal

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import func
from sqlalchemy.orm import Session

from app.assessment_models import (
    Assessment,
    AssessmentControlResponse,
    AssessmentRiskModelSelection,
    CalibratedScenario,
)
from app.calibration_engine import calibrate_assessment
from app.database import engine
from app.investment_analysis import (
    InvestmentAnalysisError,
    calculate_breakeven_expenditure,
    calculate_cost_effectiveness,
    calculate_delta_eal,
    calculate_delta_p95,
    calculate_delta_p99,
    calculate_net_benefit,
    calculate_prospective_budget_surplus_deficit,
    calculate_remaining_budget_headroom,
    evaluate_investment_analysis,
)
from app.investment_models import SecurityInvestment
from app.knowledge_models import KnowledgeBaseVersion, RiskModel
from app.models import Organisation, OrganisationMembership, Role, User
from app.prospective_cost import (
    IncompleteCostDenominatorError,
    ProspectiveCostSource,
    ProspectiveEvaluationMode,
)
from app.prospective_risk import (
    AssessmentNotApprovedError,
    clear_prospective_cache,
    evaluate_prospective_risk,
    ProposedControlMaturity,
)
from app.review_gate import submit_review
from app.schemas import (
    BudgetHeadroomOut,
    DecisionSynthesisOut,
    InvestmentAnalysisIn,
    InvestmentAnalysisOut,
    ProposedControlInvestmentIn,
)
from app.security import create_access_token, hash_password
from app.simulation_engine import run_and_persist_simulation
from app.simulation_models import SimulationRun

from sqlalchemy import event, func
from sqlalchemy.orm import Session

from app.database import engine, get_db
from app.main import app

REAL_KB_LABEL = "v1.0"


# =========================================================================
# Fixtures & Test Helpers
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
    clear_prospective_cache()
    yield
    clear_prospective_cache()


def _make_test_org_and_user(
    db: Session,
    role: Role = Role.ADMINISTRATOR,
    org_name: str | None = None,
) -> tuple[Organisation, User, str]:
    """Helper creating an organisation with placeholder name per data hygiene rules and auth token."""
    name = org_name or f"Gateway Bank {uuid.uuid4().hex[:6]}"
    org = Organisation(id=uuid.uuid4(), name=name)
    user = User(
        id=uuid.uuid4(),
        email=f"tester-{uuid.uuid4().hex[:6]}@example.invalid",
        hashed_password=hash_password("irrelevant"),
        full_name="Risk Officer",
    )
    membership = OrganisationMembership(
        id=uuid.uuid4(),
        user_id=user.id,
        organisation_id=org.id,
        role=role,
    )
    db.add_all([org, user, membership])
    db.flush()
    token = create_access_token(subject=str(user.id))
    return org, user, token


def _setup_approved_assessment(
    db: Session,
    org: Organisation,
    user: User,
    annual_cyber_budget: float | None = 100_000_000.0,
    control_responses: dict[str, str] | None = None,
    simulate_baseline: bool = True,
    status: str = "approved",
) -> tuple[Assessment, SimulationRun | None]:
    """Sets up an assessment ready for prospective analysis under Review Gate rules."""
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
        annual_cyber_budget=annual_cyber_budget,
    )
    db.add(assessment)

    for rm in risk_models:
        db.add(AssessmentRiskModelSelection(id=uuid.uuid4(), assessment_id=assessment.id, risk_model_id=rm.id))

    responses = control_responses or {
        "mfa": "advanced",
        "pam": "intermediate",
        "edr": "basic",
        "backups": "intermediate",
        "waf": "basic",
    }
    for code, maturity in responses.items():
        db.add(AssessmentControlResponse(
            id=uuid.uuid4(),
            assessment_id=assessment.id,
            control_code=code,
            maturity_level=maturity,
        ))

    db.flush()

    calibrate_assessment(db, assessment)

    if status in ("approved", "simulated"):
        submit_review(db, assessment, reviewer=user, status="approved", notes="Approved for test suite")
    elif status == "calibrated":
        pass  # leave calibrated

    sim_run: SimulationRun | None = None
    if simulate_baseline and status in ("approved", "simulated"):
        sim_run = run_and_persist_simulation(db, assessment.id)

    return assessment, sim_run


def _seed_investment(
    db: Session,
    assessment: Assessment,
    user: User,
    name: str,
    cost_type: str,
    amount: float,
    currency: str = "NGN",
    amortisation_years: int | None = None,
    period_start: date | None = None,
    period_end: date | None = None,
    is_reference_cost: bool = False,
) -> SecurityInvestment:
    inv = SecurityInvestment(
        id=uuid.uuid4(),
        assessment_id=assessment.id,
        created_by=user.id,
        name=name,
        category="product_licence",
        cost_type=cost_type,
        amount=Decimal(str(amount)),
        currency=currency,
        period_start=period_start or date(2026, 1, 1),
        period_end=period_end if cost_type == "OPEX" else None,
        amortisation_years=amortisation_years if cost_type == "CAPEX" else None,
        is_reference_cost=is_reference_cost,
    )
    db.add(inv)
    db.flush()
    return inv


# =========================================================================
# 1. Pure Synthesis Mathematics & Identities (Slice 64.1)
# =========================================================================

def test_delta_eal_identity_positive():
    """ΔEAL = Current EAL - Prospective EAL for risk reduction."""
    current = 100_000_000.0
    prospective = 60_000_000.0
    delta = calculate_delta_eal(current, prospective)
    assert delta == 40_000_000.0


def test_delta_eal_negative_non_clamping():
    """ΔEAL preserves negative values when prospective risk is higher (e.g. downgrade)."""
    current = 60_000_000.0
    prospective = 85_000_000.0
    delta = calculate_delta_eal(current, prospective)
    assert delta == -25_000_000.0
    assert delta < 0.0


def test_delta_p95_p99_identities():
    """ΔP95 and ΔP99 identities."""
    assert calculate_delta_p95(200_000_000.0, 150_000_000.0) == 50_000_000.0
    assert calculate_delta_p99(350_000_000.0, 280_000_000.0) == 70_000_000.0
    # Negative preservation
    assert calculate_delta_p95(150_000_000.0, 180_000_000.0) == -30_000_000.0
    assert calculate_delta_p99(280_000_000.0, 310_000_000.0) == -30_000_000.0


def test_net_benefit_identity_positive_and_negative():
    """Net Benefit = ΔEAL - Cprospective. Must not clamp negative and preserve Decimal precision."""
    # Positive
    nb1 = calculate_net_benefit(Decimal("40000000.0"), Decimal("15000000.0"))
    assert nb1 == Decimal("25000000.0")
    assert isinstance(nb1, Decimal)

    # Precision test with exact cents/fractional amounts
    nb_prec = calculate_net_benefit(Decimal("10000000.55"), Decimal("2000000.20"))
    assert nb_prec == Decimal("8000000.35")
    assert isinstance(nb_prec, Decimal)

    # Negative Net Benefit preserved
    nb2 = calculate_net_benefit(Decimal("10000000.0"), Decimal("25000000.0"))
    assert nb2 == Decimal("-15000000.0")
    assert isinstance(nb2, Decimal)

    # Negative ΔEAL with positive cost
    nb3 = calculate_net_benefit(Decimal("-10000000.0"), Decimal("5000000.0"))
    assert nb3 == Decimal("-15000000.0")
    assert isinstance(nb3, Decimal)


def test_cost_effectiveness_identity_and_zero_cost():
    """Cost Effectiveness = ΔEAL / Cprospective. None when Cprospective == 0. Preserves Decimal."""
    ce1 = calculate_cost_effectiveness(Decimal("40000000.0"), Decimal("20000000.0"))
    assert ce1 == Decimal("2")
    assert isinstance(ce1, Decimal)

    ce2 = calculate_cost_effectiveness(Decimal("30000000.0"), Decimal("10000000.0"))
    assert ce2 == Decimal("3")
    assert isinstance(ce2, Decimal)

    # Zero cost returns None
    assert calculate_cost_effectiveness(Decimal("40000000.0"), Decimal("0.0")) is None
    assert calculate_cost_effectiveness(Decimal("40000000.0"), 0.0) is None
    assert calculate_cost_effectiveness(Decimal("40000000.0"), Decimal("0")) is None

    # Negative delta
    ce_neg = calculate_cost_effectiveness(Decimal("-20000000.0"), Decimal("10000000.0"))
    assert ce_neg == Decimal("-2")
    assert isinstance(ce_neg, Decimal)


def test_breakeven_expenditure_identity():
    """Breakeven = ΔEAL (expenditure at which Net Benefit reaches zero). Preserves Decimal."""
    delta_eal = 45_500_000.75
    breakeven = calculate_breakeven_expenditure(Decimal(str(delta_eal)))
    assert breakeven == Decimal(str(delta_eal))
    assert isinstance(breakeven, Decimal)
    # At cost equal to breakeven, Net Benefit is zero
    assert calculate_net_benefit(Decimal(str(delta_eal)), breakeven) == Decimal("0.00")


def test_budget_headroom_identities():
    """
    Budget headroom identities:
    - Normal headroom: budget - committed
    - Surplus: headroom - prospective_cost > 0
    - Deficit: headroom - prospective_cost < 0
    - Null budget: None
    - Overbudget: negative headroom preserved
    All preserving Decimal precision.
    """
    # 1. Normal Headroom & Surplus
    budget = Decimal("100000000.0")
    committed = Decimal("60000000.0")
    headroom = calculate_remaining_budget_headroom(budget, committed)
    assert headroom == Decimal("40000000.0")
    assert isinstance(headroom, Decimal)

    surplus = calculate_prospective_budget_surplus_deficit(headroom, Decimal("30000000.0"))
    assert surplus == Decimal("10000000.0")
    assert isinstance(surplus, Decimal)

    # 2. Deficit
    deficit = calculate_prospective_budget_surplus_deficit(headroom, Decimal("50000000.0"))
    assert deficit == Decimal("-10000000.0")
    assert isinstance(deficit, Decimal)

    # 3. NULL budget returns None
    assert calculate_remaining_budget_headroom(None, committed) is None
    assert calculate_prospective_budget_surplus_deficit(None, Decimal("10000000.0")) is None

    # 4. Committed already exceeds budget (negative headroom preserved)
    overbudget_headroom = calculate_remaining_budget_headroom(Decimal("50000000.0"), Decimal("70000000.0"))
    assert overbudget_headroom == Decimal("-20000000.0")
    assert isinstance(overbudget_headroom, Decimal)

    deep_deficit = calculate_prospective_budget_surplus_deficit(overbudget_headroom, Decimal("10000000.0"))
    assert deep_deficit == Decimal("-30000000.0")
    assert isinstance(deep_deficit, Decimal)


# =========================================================================
# 2. Upstream QUAN-62 + QUAN-63 Domain Orchestration (Slice 64.2)
# =========================================================================

def test_single_control_investment_analysis(db: Session):
    """
    Evaluates single candidate control modification (PAM: intermediate -> advanced).
    With explicit candidate override cost.
    """
    org, user, _ = _make_test_org_and_user(db)
    assessment, _ = _setup_approved_assessment(db, org, user, annual_cyber_budget=100_000_000.0)

    payload = InvestmentAnalysisIn(
        proposed_controls=[
            ProposedControlInvestmentIn(
                control_code="pam",
                proposed_maturity_level="advanced",
                include_capex=True,
                capex_amount=Decimal("10000000.0"),
                amortisation_years=2,
                include_opex=True,
                opex_amount=Decimal("3000000.0"),
                source_type=ProspectiveCostSource.CUSTOMER_OVERRIDE,
                override_reason="Vendor enterprise licence quote",
            )
        ],
        reporting_currency="NGN",
        mode=ProspectiveEvaluationMode.DECISION_STRICT,
        trials=1000,
        seed=42,
    )

    result = evaluate_investment_analysis(db, assessment, payload)

    assert result.decision_ready is True
    assert result.delta_eal > 0.0
    assert result.delta_eal == pytest.approx(
        result.risk_evaluation.current_residual.eal_mean - result.risk_evaluation.prospective_future.eal_mean
    )
    assert result.delta_p95 == pytest.approx(
        result.risk_evaluation.current_residual.p95 - result.risk_evaluation.prospective_future.p95
    )
    assert result.delta_p99 == pytest.approx(
        result.risk_evaluation.current_residual.p99 - result.risk_evaluation.prospective_future.p99
    )

    # Cost: CAPEX 10M / 2 = 5M; OPEX = 3M -> Total = 8M NGN
    assert result.prospective_annualised_cost == Decimal("8000000.0")
    assert isinstance(result.prospective_annualised_cost, Decimal)

    # Net Benefit = delta_eal - 8M (strictly Decimal)
    expected_net_benefit = result.delta_eal - 8_000_000.0
    assert float(result.modelled_net_benefit) == pytest.approx(expected_net_benefit)
    assert isinstance(result.modelled_net_benefit, Decimal)

    # Cost effectiveness = delta_eal / 8M (strictly Decimal)
    expected_ce = result.delta_eal / 8_000_000.0
    assert float(result.cost_effectiveness) == pytest.approx(expected_ce)
    assert isinstance(result.cost_effectiveness, Decimal)

    # Breakeven = delta_eal (strictly Decimal)
    assert result.breakeven_expenditure == Decimal(str(result.delta_eal))
    assert isinstance(result.breakeven_expenditure, Decimal)

    # Budget headroom: budget = 100M, committed = 0 -> remaining = 100M (strictly Decimal)
    assert result.remaining_budget_headroom == 100_000_000.0
    assert isinstance(result.remaining_budget_headroom, Decimal)
    # Surplus: 100M - 8M = 92M (strictly Decimal)
    assert result.prospective_budget_surplus_deficit == 92_000_000.0
    assert isinstance(result.prospective_budget_surplus_deficit, Decimal)
    assert isinstance(result.budget_headroom.annual_cyber_budget, Decimal)
    assert isinstance(result.budget_headroom.committed_actual_annualised_spend, Decimal)


def test_portfolio_unified_execution_and_non_additivity(db: Session):
    """
    PORTFOLIO RULE:
    For a portfolio [PAM -> Advanced, EDR -> Advanced],
    execution MUST be ONE unified prospective state -> ONE Monte Carlo run.
    ΔEAL(portfolio) != ΔEAL(PAM) + ΔEAL(EDR) due to non-additivity and interaction effects.
    """
    org, user, _ = _make_test_org_and_user(db)
    assessment, _ = _setup_approved_assessment(db, org, user)

    # 1. Standalone PAM
    payload_pam = InvestmentAnalysisIn(
        proposed_controls=[
            ProposedControlInvestmentIn(
                control_code="pam",
                proposed_maturity_level="advanced",
                include_capex=True,
                capex_amount=Decimal("5000000.0"),
                amortisation_years=1,
                include_opex=False,
                source_type=ProspectiveCostSource.CUSTOMER_OVERRIDE,
            )
        ],
        trials=1000,
        seed=42,
    )
    result_pam = evaluate_investment_analysis(db, assessment, payload_pam)

    # 2. Standalone EDR
    payload_edr = InvestmentAnalysisIn(
        proposed_controls=[
            ProposedControlInvestmentIn(
                control_code="edr",
                proposed_maturity_level="advanced",
                include_capex=True,
                capex_amount=Decimal("5000000.0"),
                amortisation_years=1,
                include_opex=False,
                source_type=ProspectiveCostSource.CUSTOMER_OVERRIDE,
            )
        ],
        trials=1000,
        seed=42,
    )
    result_edr = evaluate_investment_analysis(db, assessment, payload_edr)

    # 3. Portfolio [PAM + EDR]
    payload_portfolio = InvestmentAnalysisIn(
        proposed_controls=[
            ProposedControlInvestmentIn(
                control_code="pam",
                proposed_maturity_level="advanced",
                include_capex=True,
                capex_amount=Decimal("5000000.0"),
                amortisation_years=1,
                include_opex=False,
                source_type=ProspectiveCostSource.CUSTOMER_OVERRIDE,
            ),
            ProposedControlInvestmentIn(
                control_code="edr",
                proposed_maturity_level="advanced",
                include_capex=True,
                capex_amount=Decimal("5000000.0"),
                amortisation_years=1,
                include_opex=False,
                source_type=ProspectiveCostSource.CUSTOMER_OVERRIDE,
            ),
        ],
        trials=1000,
        seed=42,
    )
    result_portfolio = evaluate_investment_analysis(db, assessment, payload_portfolio)

    sum_of_deltas = result_pam.delta_eal + result_edr.delta_eal
    portfolio_delta = result_portfolio.delta_eal

    # Verify non-additivity: portfolio delta is NOT simply the arithmetic sum of deltas
    assert portfolio_delta != sum_of_deltas
    assert portfolio_delta > 0.0

    # Costs ARE additive: 5M + 5M = 10M
    assert result_portfolio.prospective_annualised_cost == Decimal("10000000.0")


def test_decision_strict_missing_cost_raises_error(db: Session):
    """
    In DECISION_STRICT mode, when candidate controls lack cost data (and KB benchmarks are NULL),
    raises IncompleteCostDenominatorError to prevent invalid decision synthesis.
    """
    org, user, _ = _make_test_org_and_user(db)
    assessment, _ = _setup_approved_assessment(db, org, user)

    payload = InvestmentAnalysisIn(
        proposed_controls=[
            ProposedControlInvestmentIn(
                control_code="pam",
                proposed_maturity_level="advanced",
                # No candidate amounts provided -> looks up KB benchmarks which are NULL in KB v1
            )
        ],
        mode=ProspectiveEvaluationMode.DECISION_STRICT,
    )

    with pytest.raises(IncompleteCostDenominatorError) as exc_info:
        evaluate_investment_analysis(db, assessment, payload)

    assert "DECISION_STRICT" in str(exc_info.value)
    assert len(exc_info.value.missing_controls) > 0
    assert exc_info.value.missing_controls[0].control_code == "pam"


def test_diagnostic_mode_returns_decision_ready_false(db: Session):
    """
    In DIAGNOSTIC mode, missing cost data does NOT raise an error; returns HTTP 200 equivalent
    with decision_ready=False and structured missing-cost diagnostics.
    """
    org, user, _ = _make_test_org_and_user(db)
    assessment, _ = _setup_approved_assessment(db, org, user)

    payload = InvestmentAnalysisIn(
        proposed_controls=[
            ProposedControlInvestmentIn(
                control_code="pam",
                proposed_maturity_level="advanced",
                # Missing candidate cost
            )
        ],
        mode=ProspectiveEvaluationMode.DIAGNOSTIC,
        trials=500,
        seed=42,
    )

    result = evaluate_investment_analysis(db, assessment, payload)

    assert result.decision_ready is False
    assert result.modelled_net_benefit is None
    assert result.cost_effectiveness is None
    assert result.prospective_budget_surplus_deficit is None
    assert result.status_reason is not None
    assert "Decision not ready" in result.status_reason
    assert len(result.missing_cost_controls) > 0
    assert result.missing_cost_controls[0].control_code == "pam"
    # Risk metrics are still computed
    assert result.delta_eal is not None


def test_zero_cost_candidate_handles_none_cost_effectiveness(db: Session):
    """When candidate cost evaluates to zero, Cost Effectiveness is None."""
    org, user, _ = _make_test_org_and_user(db)
    assessment, _ = _setup_approved_assessment(db, org, user)

    payload = InvestmentAnalysisIn(
        proposed_controls=[
            ProposedControlInvestmentIn(
                control_code="pam",
                proposed_maturity_level="intermediate",  # same as current -> no-op
                include_capex=False,
                include_opex=False,
            )
        ],
        mode=ProspectiveEvaluationMode.DECISION_STRICT,
        trials=500,
    )

    result = evaluate_investment_analysis(db, assessment, payload)

    assert result.decision_ready is True
    assert result.prospective_annualised_cost == Decimal("0")
    assert result.cost_effectiveness is None
    assert result.modelled_net_benefit == 0.0


def test_negative_delta_eal_on_downgrade(db: Session):
    """When a control is downgraded, exposure increases -> ΔEAL < 0, Net Benefit < 0."""
    org, user, _ = _make_test_org_and_user(db)
    # Current posture has MFA = advanced
    assessment, _ = _setup_approved_assessment(
        db, org, user, control_responses={"mfa": "advanced", "pam": "advanced"}
    )

    payload = InvestmentAnalysisIn(
        proposed_controls=[
            ProposedControlInvestmentIn(
                control_code="mfa",
                proposed_maturity_level="not_implemented",  # Severe downgrade
                include_capex=True,
                capex_amount=Decimal("1000000.0"),
                amortisation_years=1,
                include_opex=False,
                source_type=ProspectiveCostSource.CUSTOMER_OVERRIDE,
            )
        ],
        trials=1000,
        seed=42,
    )

    result = evaluate_investment_analysis(db, assessment, payload)

    assert result.delta_eal < 0.0
    assert result.modelled_net_benefit < 0.0
    assert result.breakeven_expenditure < 0.0


def test_deterministic_repeatability_and_lru_cache_hit(db: Session):
    """Verifies that seed 42 produces deterministic results and warms the LRU cache."""
    org, user, _ = _make_test_org_and_user(db)
    assessment, _ = _setup_approved_assessment(db, org, user)

    payload = InvestmentAnalysisIn(
        proposed_controls=[
            ProposedControlInvestmentIn(
                control_code="pam",
                proposed_maturity_level="advanced",
                include_capex=True,
                capex_amount=Decimal("4000000.0"),
                amortisation_years=2,
                include_opex=False,
                source_type=ProspectiveCostSource.CUSTOMER_OVERRIDE,
            )
        ],
        trials=500,
        seed=42,
    )

    # First run: cold
    res1 = evaluate_investment_analysis(db, assessment, payload)
    assert res1.is_cached is False

    # Second run: warm / cached from QUAN-62
    res2 = evaluate_investment_analysis(db, assessment, payload)
    assert res2.is_cached is True
    assert res2.delta_eal == res1.delta_eal
    assert res2.delta_p95 == res1.delta_p95
    assert res2.delta_p99 == res1.delta_p99
    assert res2.modelled_net_benefit == res1.modelled_net_benefit


# =========================================================================
# 3. Actual Investment & Budget Headroom Integration (Slice 64.3)
# =========================================================================

def test_budget_headroom_with_actual_and_reference_investments(db: Session):
    """
    Tests budget headroom integration:
    - Annual cyber budget: 80,000,000 NGN
    - Actual investment: OPEX 10,000,000 NGN
    - Actual investment: CAPEX 20,000,000 NGN (amortised over 2 yrs = 10,000,000/yr)
    - Total committed spend = 20,000,000 NGN
    - Reference cost: 50,000,000 NGN (EXCLUDED from committed spend)
    - Remaining budget headroom = 80M - 20M = 60,000,000 NGN
    - Prospective cost = 15,000,000 NGN
    - Prospective surplus = 60M - 15M = 45,000,000 NGN
    """
    org, user, _ = _make_test_org_and_user(db)
    assessment, _ = _setup_approved_assessment(db, org, user, annual_cyber_budget=80_000_000.0)

    # Seed actual OPEX
    _seed_investment(
        db, assessment, user, "SIEM Licence", "OPEX", 10_000_000.0,
        currency="NGN", period_start=date(2026, 1, 1), period_end=date(2027, 1, 1),
    )
    # Seed actual CAPEX
    _seed_investment(
        db, assessment, user, "Firewall Hardware", "CAPEX", 20_000_000.0,
        currency="NGN", amortisation_years=2,
    )
    # Seed Reference Cost (MUST BE EXCLUDED)
    _seed_investment(
        db, assessment, user, "Industry Reference Cost", "CAPEX", 50_000_000.0,
        currency="NGN", amortisation_years=1, is_reference_cost=True,
    )

    payload = InvestmentAnalysisIn(
        proposed_controls=[
            ProposedControlInvestmentIn(
                control_code="pam",
                proposed_maturity_level="advanced",
                include_capex=True,
                capex_amount=Decimal("15000000.0"),
                amortisation_years=1,
                include_opex=False,
                source_type=ProspectiveCostSource.CUSTOMER_OVERRIDE,
            )
        ],
        trials=500,
    )

    result = evaluate_investment_analysis(db, assessment, payload)

    headroom = result.budget_headroom
    assert headroom.annual_cyber_budget == 80_000_000.0
    assert isinstance(headroom.annual_cyber_budget, Decimal)
    # 10M OPEX + 10M CAPEX = 20M committed spend (reference cost excluded)
    assert float(headroom.committed_actual_annualised_spend) == pytest.approx(20_000_000.0, rel=1e-3)
    assert isinstance(headroom.committed_actual_annualised_spend, Decimal)
    assert headroom.actual_investments_count == 2
    assert headroom.reference_investments_count == 1

    expected_remaining = Decimal("80000000.0") - headroom.committed_actual_annualised_spend
    assert result.remaining_budget_headroom == expected_remaining
    assert isinstance(result.remaining_budget_headroom, Decimal)

    expected_surplus = expected_remaining - Decimal("15000000.0")
    assert result.prospective_budget_surplus_deficit == expected_surplus
    assert isinstance(result.prospective_budget_surplus_deficit, Decimal)


def test_budget_headroom_null_budget(db: Session):
    """When assessment.annual_cyber_budget is None, headroom and surplus/deficit are None."""
    org, user, _ = _make_test_org_and_user(db)
    assessment, _ = _setup_approved_assessment(db, org, user, annual_cyber_budget=None)

    _seed_investment(
        db, assessment, user, "EDR Licence", "OPEX", 5_000_000.0,
        currency="NGN", period_start=date(2026, 1, 1), period_end=date(2027, 1, 1),
    )

    payload = InvestmentAnalysisIn(
        proposed_controls=[
            ProposedControlInvestmentIn(
                control_code="pam",
                proposed_maturity_level="advanced",
                include_capex=True,
                capex_amount=Decimal("5000000.0"),
                amortisation_years=1,
                include_opex=False,
                source_type=ProspectiveCostSource.CUSTOMER_OVERRIDE,
            )
        ],
        trials=500,
    )

    result = evaluate_investment_analysis(db, assessment, payload)

    assert result.budget_headroom.annual_cyber_budget is None
    assert result.remaining_budget_headroom is None
    assert result.prospective_budget_surplus_deficit is None
    # But committed actual spend is still tracked
    assert result.budget_headroom.committed_actual_annualised_spend > 0.0


def test_foreign_currency_actual_and_prospective_isolation(db: Session):
    """Foreign currencies for both actual and prospective spend are isolated without FX blending."""
    org, user, _ = _make_test_org_and_user(db)
    assessment, _ = _setup_approved_assessment(db, org, user, annual_cyber_budget=100_000_000.0)

    # Actual USD spend
    _seed_investment(
        db, assessment, user, "Cloud WAF", "OPEX", 20_000.0,
        currency="USD", period_start=date(2026, 1, 1), period_end=date(2027, 1, 1),
    )

    # Prospective USD cost item
    payload = InvestmentAnalysisIn(
        proposed_controls=[
            ProposedControlInvestmentIn(
                control_code="waf",
                proposed_maturity_level="advanced",
                include_capex=True,
                capex_amount=Decimal("10000.0"),
                amortisation_years=1,
                include_opex=False,
                currency="USD",
                source_type=ProspectiveCostSource.CUSTOMER_OVERRIDE,
            )
        ],
        reporting_currency="NGN",
        trials=500,
    )

    result = evaluate_investment_analysis(db, assessment, payload)

    # Actual spend in NGN is 0, USD spend isolated
    assert result.budget_headroom.committed_actual_annualised_spend == 0.0
    assert "USD" in result.budget_headroom.non_matching_annualised_actual_spend

    # Prospective cost in NGN is 0, USD cost isolated in cost evaluation
    assert result.prospective_annualised_cost == Decimal("0")
    assert "USD" in result.cost_evaluation.isolated_foreign_costs
    assert result.cost_evaluation.isolated_foreign_costs["USD"] == Decimal("10000.0")


# =========================================================================
# 4. REST API, Security, & Integration Verification (Slice 64.4)
# =========================================================================

def test_api_unauthenticated_returns_401(client: TestClient, db: Session):
    """POST /api/assessments/{id}/investment-analysis without auth token returns 401."""
    assessment_id = uuid.uuid4()
    res = client.post(
        f"/api/assessments/{assessment_id}/investment-analysis",
        json={"proposed_controls": [{"control_code": "pam", "proposed_maturity_level": "advanced"}]},
    )
    assert res.status_code == 401


def test_api_cross_tenant_returns_403(client: TestClient, db: Session):
    """Accessing an assessment belonging to another organisation returns 403."""
    org1, user1, token1 = _make_test_org_and_user(db, org_name="Gateway Bank Alpha")
    org2, user2, token2 = _make_test_org_and_user(db, org_name="Gateway Bank Beta")

    assessment, _ = _setup_approved_assessment(db, org1, user1)

    res = client.post(
        f"/api/assessments/{assessment.id}/investment-analysis",
        headers={"Authorization": f"Bearer {token2}"},
        json={"proposed_controls": [{"control_code": "pam", "proposed_maturity_level": "advanced"}]},
    )
    assert res.status_code == 403


def test_api_all_four_authorized_roles_succeed(client: TestClient, db: Session):
    """RISK_ANALYST, CISO, EXECUTIVE, and ADMINISTRATOR are all authorized to run investment analysis."""
    roles = [Role.RISK_ANALYST, Role.CISO, Role.EXECUTIVE, Role.ADMINISTRATOR]

    for role in roles:
        org, user, token = _make_test_org_and_user(db, role=role)
        assessment, _ = _setup_approved_assessment(db, org, user)

        payload = {
            "proposed_controls": [
                {
                    "control_code": "pam",
                    "proposed_maturity_level": "advanced",
                    "include_capex": True,
                    "capex_amount": 5000000.0,
                    "amortisation_years": 1,
                    "include_opex": False,
                    "source_type": "CUSTOMER_OVERRIDE",
                }
            ],
            "trials": 500,
            "seed": 42,
        }

        res = client.post(
            f"/api/assessments/{assessment.id}/investment-analysis",
            headers={"Authorization": f"Bearer {token}"},
            json=payload,
        )
        assert res.status_code == 200, f"Role {role} failed with status {res.status_code}: {res.text}"
        data = res.json()
        assert data["decision_ready"] is True
        assert data["delta_eal"] > 0.0


def test_api_review_gate_unapproved_returns_400(client: TestClient, db: Session):
    """
    Review Gate enforcement:
    Draft or calibrated (unapproved) assessments MUST return HTTP 400.
    """
    org, user, token = _make_test_org_and_user(db)
    # Assessment in "calibrated" status (not approved)
    assessment, _ = _setup_approved_assessment(db, org, user, status="calibrated")

    res = client.post(
        f"/api/assessments/{assessment.id}/investment-analysis",
        headers={"Authorization": f"Bearer {token}"},
        json={"proposed_controls": [{"control_code": "pam", "proposed_maturity_level": "advanced"}]},
    )
    assert res.status_code == 400
    assert "unapproved" in res.json()["detail"].lower()


def test_api_empty_proposed_controls_returns_422(client: TestClient, db: Session):
    """Request contract requires at least one proposed control; empty list returns 422."""
    org, user, token = _make_test_org_and_user(db)
    assessment, _ = _setup_approved_assessment(db, org, user)

    res = client.post(
        f"/api/assessments/{assessment.id}/investment-analysis",
        headers={"Authorization": f"Bearer {token}"},
        json={"proposed_controls": []},
    )
    assert res.status_code == 422
    errors = res.json()["detail"]
    assert any("proposed_controls" in str(err) for err in errors)


def test_investment_analysis_in_empty_controls_validation():
    """InvestmentAnalysisIn schema rejects empty proposed_controls list."""
    with pytest.raises(ValueError):
        InvestmentAnalysisIn(proposed_controls=[])


def test_api_decision_strict_incomplete_cost_returns_422(client: TestClient, db: Session):
    """
    In DECISION_STRICT mode, missing cost denominator produces HTTP 422 with structured diagnostics.
    """
    org, user, token = _make_test_org_and_user(db)
    assessment, _ = _setup_approved_assessment(db, org, user)

    payload = {
        "proposed_controls": [
            {
                "control_code": "pam",
                "proposed_maturity_level": "advanced",
                # Omit candidate cost
            }
        ],
        "mode": "DECISION_STRICT",
    }

    res = client.post(
        f"/api/assessments/{assessment.id}/investment-analysis",
        headers={"Authorization": f"Bearer {token}"},
        json=payload,
    )
    assert res.status_code == 422
    detail = res.json()["detail"]
    assert "missing_controls" in detail
    assert len(detail["missing_controls"]) > 0
    assert detail["missing_controls"][0]["control_code"] == "pam"


def test_api_diagnostic_mode_returns_200_with_decision_ready_false(client: TestClient, db: Session):
    """
    In DIAGNOSTIC mode, missing cost returns HTTP 200 with decision_ready=False and diagnostics.
    """
    org, user, token = _make_test_org_and_user(db)
    assessment, _ = _setup_approved_assessment(db, org, user)

    payload = {
        "proposed_controls": [
            {
                "control_code": "pam",
                "proposed_maturity_level": "advanced",
                # Omit candidate cost
            }
        ],
        "mode": "DIAGNOSTIC",
        "trials": 500,
    }

    res = client.post(
        f"/api/assessments/{assessment.id}/investment-analysis",
        headers={"Authorization": f"Bearer {token}"},
        json=payload,
    )
    assert res.status_code == 200
    data = res.json()
    assert data["decision_ready"] is False
    assert data["modelled_net_benefit"] is None
    assert data["cost_effectiveness"] is None
    assert len(data["missing_cost_controls"]) > 0


def test_api_canonical_and_v1_route_parity(client: TestClient, db: Session):
    """Verifies that /api and /api/v1 routes return identical responses."""
    org, user, token = _make_test_org_and_user(db)
    assessment, _ = _setup_approved_assessment(db, org, user)

    payload = {
        "proposed_controls": [
            {
                "control_code": "pam",
                "proposed_maturity_level": "advanced",
                "include_capex": True,
                "capex_amount": 2000000.0,
                "amortisation_years": 1,
                "include_opex": False,
                "source_type": "CUSTOMER_OVERRIDE",
            }
        ],
        "trials": 500,
        "seed": 42,
    }

    res_canonical = client.post(
        f"/api/assessments/{assessment.id}/investment-analysis",
        headers={"Authorization": f"Bearer {token}"},
        json=payload,
    )
    clear_prospective_cache()
    res_v1 = client.post(
        f"/api/v1/assessments/{assessment.id}/investment-analysis",
        headers={"Authorization": f"Bearer {token}"},
        json=payload,
    )

    assert res_canonical.status_code == 200
    assert res_v1.status_code == 200
    assert res_canonical.json() == res_v1.json()


def test_api_zero_database_mutations(client: TestClient, db: Session):
    """
    Transient What-If Guarantee:
    Verifies that calling the investment analysis endpoint produces ZERO database entity mutations.
    """
    org, user, token = _make_test_org_and_user(db)
    assessment, _ = _setup_approved_assessment(db, org, user)

    # Snapshot entity counts before
    count_assessments_before = db.query(func.count(Assessment.id)).scalar()
    count_investments_before = db.query(func.count(SecurityInvestment.id)).scalar()
    count_sim_runs_before = db.query(func.count(SimulationRun.id)).scalar()

    payload = {
        "proposed_controls": [
            {
                "control_code": "pam",
                "proposed_maturity_level": "advanced",
                "include_capex": True,
                "capex_amount": 5000000.0,
                "amortisation_years": 1,
                "include_opex": True,
                "opex_amount": 2000000.0,
                "source_type": "CUSTOMER_OVERRIDE",
            }
        ],
        "trials": 500,
        "seed": 42,
    }

    res = client.post(
        f"/api/assessments/{assessment.id}/investment-analysis",
        headers={"Authorization": f"Bearer {token}"},
        json=payload,
    )
    assert res.status_code == 200

    # Snapshot entity counts after
    count_assessments_after = db.query(func.count(Assessment.id)).scalar()
    count_investments_after = db.query(func.count(SecurityInvestment.id)).scalar()
    count_sim_runs_after = db.query(func.count(SimulationRun.id)).scalar()

    assert count_assessments_before == count_assessments_after
    assert count_investments_before == count_investments_after
    assert count_sim_runs_before == count_sim_runs_after


def test_api_performance_latency_cold_vs_warm(client: TestClient, db: Session):
    """
    Performance verification:
    Measures and compares cold evaluation latency vs warm/cache-hit latency.
    """
    org, user, token = _make_test_org_and_user(db)
    assessment, _ = _setup_approved_assessment(db, org, user)

    payload = {
        "proposed_controls": [
            {
                "control_code": "pam",
                "proposed_maturity_level": "advanced",
                "include_capex": True,
                "capex_amount": 10000000.0,
                "amortisation_years": 2,
                "include_opex": False,
                "source_type": "CUSTOMER_OVERRIDE",
            }
        ],
        "trials": 1000,
        "seed": 42,
    }

    # Cold evaluation
    t0 = time.perf_counter()
    res_cold = client.post(
        f"/api/assessments/{assessment.id}/investment-analysis",
        headers={"Authorization": f"Bearer {token}"},
        json=payload,
    )
    cold_latency = time.perf_counter() - t0
    assert res_cold.status_code == 200
    assert res_cold.json()["is_cached"] is False

    # Warm evaluation (cache hit)
    t1 = time.perf_counter()
    res_warm = client.post(
        f"/api/assessments/{assessment.id}/investment-analysis",
        headers={"Authorization": f"Bearer {token}"},
        json=payload,
    )
    warm_latency = time.perf_counter() - t1
    assert res_warm.status_code == 200
    assert res_warm.json()["is_cached"] is True

    print(f"\n[Performance Latency] Cold: {cold_latency*1000:.2f}ms | Warm: {warm_latency*1000:.2f}ms")
    # Warm execution should be significantly faster than cold Monte Carlo execution
    assert warm_latency < cold_latency


def test_api_invalid_control_code_returns_422(client: TestClient, db: Session):
    """Unknown control code produces HTTP 422."""
    org, user, token = _make_test_org_and_user(db)
    assessment, _ = _setup_approved_assessment(db, org, user)

    payload = {
        "proposed_controls": [
            {
                "control_code": "non_existent_control_xyz",
                "proposed_maturity_level": "advanced",
                "include_capex": True,
                "capex_amount": 1000000.0,
                "amortisation_years": 1,
                "include_opex": False,
                "source_type": "CUSTOMER_OVERRIDE",
            }
        ]
    }
    res = client.post(
        f"/api/assessments/{assessment.id}/investment-analysis",
        headers={"Authorization": f"Bearer {token}"},
        json=payload,
    )
    assert res.status_code == 422
    assert "not recognized" in res.json()["detail"].lower()


def test_api_duplicate_control_returns_422(client: TestClient, db: Session):
    """Duplicate control code in proposed_controls produces HTTP 422."""
    org, user, token = _make_test_org_and_user(db)
    assessment, _ = _setup_approved_assessment(db, org, user)

    payload = {
        "proposed_controls": [
            {
                "control_code": "pam",
                "proposed_maturity_level": "advanced",
                "include_capex": True,
                "capex_amount": 1000000.0,
                "amortisation_years": 1,
                "include_opex": False,
                "source_type": "CUSTOMER_OVERRIDE",
            },
            {
                "control_code": "pam",
                "proposed_maturity_level": "intermediate",
                "include_capex": True,
                "capex_amount": 2000000.0,
                "amortisation_years": 1,
                "include_opex": False,
                "source_type": "CUSTOMER_OVERRIDE",
            },
        ]
    }
    res = client.post(
        f"/api/assessments/{assessment.id}/investment-analysis",
        headers={"Authorization": f"Bearer {token}"},
        json=payload,
    )
    assert res.status_code == 422
    assert "duplicate" in res.json()["detail"].lower()


def test_api_invalid_maturity_level_returns_422(client: TestClient, db: Session):
    """Unrecognized maturity level produces HTTP 422."""
    org, user, token = _make_test_org_and_user(db)
    assessment, _ = _setup_approved_assessment(db, org, user)

    payload = {
        "proposed_controls": [
            {
                "control_code": "pam",
                "proposed_maturity_level": "ultra_super_secure",
                "include_capex": True,
                "capex_amount": 1000000.0,
                "amortisation_years": 1,
                "include_opex": False,
                "source_type": "CUSTOMER_OVERRIDE",
            }
        ]
    }
    res = client.post(
        f"/api/assessments/{assessment.id}/investment-analysis",
        headers={"Authorization": f"Bearer {token}"},
        json=payload,
    )
    assert res.status_code == 422
    assert "invalid maturity level" in res.json()["detail"].lower()


def test_api_conflicting_source_claim_returns_422(client: TestClient, db: Session):
    """Competing or contradictory source claims produce HTTP 422."""
    org, user, token = _make_test_org_and_user(db)
    assessment, _ = _setup_approved_assessment(db, org, user)

    payload = {
        "proposed_controls": [
            {
                "control_code": "pam",
                "proposed_maturity_level": "advanced",
                "include_capex": True,
                "capex_amount": 1000000.0,
                "amortisation_years": 1,
                "capex_source_type": "KB_BENCHMARK",  # Cannot declare KB_BENCHMARK as override source
                "include_opex": False,
            }
        ]
    }
    res = client.post(
        f"/api/assessments/{assessment.id}/investment-analysis",
        headers={"Authorization": f"Bearer {token}"},
        json=payload,
    )
    assert res.status_code == 422


def test_api_invalid_amortisation_years_returns_422(client: TestClient, db: Session):
    """CAPEX without amortisation_years produces HTTP 422."""
    org, user, token = _make_test_org_and_user(db)
    assessment, _ = _setup_approved_assessment(db, org, user)

    payload = {
        "proposed_controls": [
            {
                "control_code": "pam",
                "proposed_maturity_level": "advanced",
                "include_capex": True,
                "capex_amount": 1000000.0,
                "amortisation_years": 0,  # Invalid: must be >= 1
                "include_opex": False,
                "source_type": "CUSTOMER_OVERRIDE",
            }
        ]
    }
    res = client.post(
        f"/api/assessments/{assessment.id}/investment-analysis",
        headers={"Authorization": f"Bearer {token}"},
        json=payload,
    )
    assert res.status_code == 422


def test_cost_provenance_preservation(client: TestClient, db: Session):
    """Verifies that cost provenance metadata (source type, reference, reason) is fully preserved."""
    org, user, token = _make_test_org_and_user(db)
    assessment, _ = _setup_approved_assessment(db, org, user)

    payload = {
        "proposed_controls": [
            {
                "control_code": "pam",
                "proposed_maturity_level": "advanced",
                "include_capex": True,
                "capex_amount": 8000000.0,
                "amortisation_years": 2,
                "capex_source_type": "VENDOR_QUOTE",
                "capex_source_reference": "CyberArk-Quote-2026-Q3",
                "capex_override_reason": "Signed commercial proposal",
                "include_opex": False,
            }
        ],
        "trials": 500,
        "seed": 42,
    }

    res = client.post(
        f"/api/assessments/{assessment.id}/investment-analysis",
        headers={"Authorization": f"Bearer {token}"},
        json=payload,
    )
    assert res.status_code == 200
    data = res.json()
    items = data["cost_evaluation"]["items"]
    assert len(items) == 1
    item = items[0]
    assert item["provenance"]["source_type"] == "VENDOR_QUOTE"
    assert item["provenance"]["source_reference"] == "CyberArk-Quote-2026-Q3"
    assert item["provenance"]["override_reason"] == "Signed commercial proposal"
    assert item["provenance"]["is_override"] is True


def test_budget_headroom_deficit_when_committed_exceeds_budget(db: Session):
    """When committed actual spend already exceeds annual budget, negative headroom is preserved."""
    org, user, _ = _make_test_org_and_user(db)
    # Annual budget 50M
    assessment, _ = _setup_approved_assessment(db, org, user, annual_cyber_budget=50_000_000.0)

    # Actual committed spend: 75M
    _seed_investment(
        db, assessment, user, "Heavy Infra Spend", "CAPEX", 75_000_000.0,
        currency="NGN", amortisation_years=1,
    )

    payload = InvestmentAnalysisIn(
        proposed_controls=[
            ProposedControlInvestmentIn(
                control_code="pam",
                proposed_maturity_level="advanced",
                include_capex=True,
                capex_amount=Decimal("10000000.0"),
                amortisation_years=1,
                include_opex=False,
                source_type=ProspectiveCostSource.CUSTOMER_OVERRIDE,
            )
        ],
        trials=500,
        seed=42,
    )

    result = evaluate_investment_analysis(db, assessment, payload)

    # Headroom = 50M - 75M = -25M
    assert result.remaining_budget_headroom == -25_000_000.0
    # Surplus/deficit = -25M - 10M = -35M (deep deficit)
    assert result.prospective_budget_surplus_deficit == -35_000_000.0
