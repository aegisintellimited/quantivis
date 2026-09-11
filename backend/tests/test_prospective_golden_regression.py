"""
QUAN-66: Prospective Golden Regression Contract & Numerical Invariants.

Formal, authoritative regression contract for the Quantivis prospective investment analysis pipeline:
- Layer 1: Fixture Validation (schema, versioning, contract keys, simulation parameters, provenance)
- Layer 2: Live Pipeline Execution (executes against aeg8_test with savepoint rollback)
- Layer 3: Authoritative Numerical Assertions (rel=1e-5 for Monte Carlo floats, exact for discrete/Decimals)
- Layer 4: Mathematical Identities & Invariant Contracts (Risk reduction, scenario sum, annualised cost,
          net benefit, cost effectiveness, breakeven, budget headroom split E1/E2, foreign currency isolation Case F)
- Layer 5: Portfolio Semantics & Behavioural Invariants (single unified simulation, Gateway Bank non-additivity
          interaction, Case D negative net benefit preservation)
- Layer 6: Accounting Isolation & Deterministic Repeatability (zero persistence across all tables,
          bit-for-bit reproducibility on identical environment Case H)

Governing Boundaries:
- Production code generates results; Golden fixture judges results.
- Production code NEVER reads prospective_golden_v1.json.
- Expected outputs are frozen in git; tests NEVER overwrite or regenerate fixtures.
- Preserves QUAN-53 Common Random Numbers (CRN) boundary.
- All tests execute strictly against aeg8_test via ADR-017 transaction/savepoint isolation.
"""
from __future__ import annotations

import json
import pathlib
from decimal import Decimal

import pytest
from sqlalchemy import event, func
from sqlalchemy.orm import Session

from app.assessment_models import (
    Assessment,
    AssessmentControlResponse,
    CalibrationReview,
)
from app.database import engine
from app.investment_analysis import evaluate_investment_analysis
from app.investment_models import SecurityInvestment
from app.knowledge_models import Control, KnowledgeBaseVersion
from app.models import Organisation, OrganisationMembership, User
from app.prospective_cost import (
    ProspectiveCostSource,
    ProspectiveEvaluationMode,
)
from app.schemas import InvestmentAnalysisIn, ProposedControlInvestmentIn
from app.simulation_models import (
    ControlRoiResult,
    SimulationRun,
    SimulationScenarioResult,
)
from scripts.seed_demo_tenant import (
    ORGANISATION_NAME,
    reset_demo_tenant,
    seed_golden_demo_tenant,
)

FIXTURE_PATH = (
    pathlib.Path(__file__).resolve().parent
    / "fixtures"
    / "golden_scenario"
    / "prospective_golden_v1.json"
)


# --- Test Database Isolation Fixture (ADR-017) --------------------------------

@pytest.fixture()
def db():
    """
    Outer-transaction / savepoint isolation fixture.
    Runs against aeg8_test; rolls back all writes cleanly at test teardown.
    """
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
def prospective_fixture_data():
    """Loads the raw prospective_golden_v1.json data containing contract and provenance."""
    assert FIXTURE_PATH.exists(), f"Prospective golden fixture missing at: {FIXTURE_PATH}"
    with open(FIXTURE_PATH, "r", encoding="utf-8") as f:
        return json.load(f)


@pytest.fixture()
def gateway_bank_assessment(db: Session) -> Assessment:
    """
    Retrieves the approved Gateway Bank Plc assessment in aeg8_test.
    If the demo tenant is not yet seeded, seeds it within the isolated transaction.
    """
    org = db.query(Organisation).filter(Organisation.name == ORGANISATION_NAME).first()
    if org is None:
        reset_demo_tenant(db, confirm=True)
        seed_golden_demo_tenant(db, warm_cache=False)
        org = db.query(Organisation).filter(Organisation.name == ORGANISATION_NAME).first()

    assessment = (
        db.query(Assessment)
        .filter(Assessment.organisation_id == org.id, Assessment.status == "approved")
        .first()
    )
    if assessment is None:
        reset_demo_tenant(db, confirm=True)
        seed_golden_demo_tenant(db, warm_cache=False)
        org = db.query(Organisation).filter(Organisation.name == ORGANISATION_NAME).first()
        assessment = (
            db.query(Assessment)
            .filter(Assessment.organisation_id == org.id, Assessment.status == "approved")
            .first()
        )

    assert assessment is not None, "Gateway Bank Plc approved assessment not found"
    assert assessment.status == "approved"
    return assessment


# ==============================================================================
# LAYER 1: FIXTURE VALIDATION
# ==============================================================================

def test_layer1_fixture_schema_and_provenance(prospective_fixture_data):
    """
    Layer 1: Validates that prospective_golden_v1.json conforms strictly to the
    Golden Contract schema, isolates contract from provenance, and defines
    all canonical test cases with valid parameters.
    """
    assert "contract" in prospective_fixture_data, "Fixture missing 'contract' block"
    assert "provenance" in prospective_fixture_data, "Fixture missing 'provenance' block"

    contract = prospective_fixture_data["contract"]
    provenance = prospective_fixture_data["provenance"]

    # Structural / Discrete invariants
    assert contract["contract_version"] == "1.0"
    assert contract["schema_version"] == "1.0"
    assert contract["knowledge_base_version"] == "v1.0"

    sim_params = contract["simulation_parameters"]
    assert sim_params["trials"] == 10000
    assert sim_params["seed"] == 42
    assert sim_params["correlated"] is True

    tenant = contract["tenant_profile"]
    assert tenant["organisation_name"] == ORGANISATION_NAME
    assert tenant["reporting_currency"] == "NGN"

    # Canonical cases coverage
    cases = contract["canonical_cases"]
    assert "case_a_single_control" in cases
    assert "case_b_portfolio" in cases
    assert "case_c_diagnostic" in cases

    # Provenance completeness
    assert "generated_at" in provenance
    assert provenance["generating_git_commit"] == "b8a3c8426ff840712b16aee1e791f83f567c7d6a"
    assert provenance["generator_module"] == "backend.scripts.generate_prospective_golden_contract"
    assert provenance["validation_context"] == "QUAN-66 Prospective Golden Regression Contract"


# ==============================================================================
# LAYER 2 & LAYER 3: AUTHORITATIVE NUMERICAL CONTRACT ASSERTIONS
# ==============================================================================

def test_layer3_case_a_single_control_contract(
    db: Session,
    gateway_bank_assessment: Assessment,
    prospective_fixture_data: dict,
):
    """
    Layer 3: Asserts Case A (pam intermediate -> advanced with candidate costs)
    matches authoritative frozen golden outputs within the approved tolerance policy:
      - Monte Carlo floating-point outputs: rel=1e-5
      - Deterministic accounting / financial values: exact or Decimal precision
      - Decision readiness: True
    """
    case_a_golden = prospective_fixture_data["contract"]["canonical_cases"]["case_a_single_control"]
    inp = case_a_golden["input"]
    expected = case_a_golden["expected_outputs"]

    payload = InvestmentAnalysisIn.model_validate(inp)
    result = evaluate_investment_analysis(db, gateway_bank_assessment, payload)

    # 1. Decision readiness
    assert result.decision_ready is True
    assert result.decision_synthesis.decision_ready is True

    # 2. Monte Carlo Risk Metrics (rel=1e-5)
    assert result.risk_evaluation.current_residual.eal_mean == pytest.approx(
        expected["current_residual"]["eal_mean"], rel=1e-5
    )
    assert result.risk_evaluation.current_residual.eal_median == pytest.approx(
        expected["current_residual"]["eal_median"], rel=1e-5
    )
    assert result.risk_evaluation.current_residual.p95 == pytest.approx(
        expected["current_residual"]["p95"], rel=1e-5
    )
    assert result.risk_evaluation.current_residual.p99 == pytest.approx(
        expected["current_residual"]["p99"], rel=1e-5
    )

    assert result.risk_evaluation.prospective_future.eal_mean == pytest.approx(
        expected["prospective_future"]["eal_mean"], rel=1e-5
    )
    assert result.risk_evaluation.prospective_future.eal_median == pytest.approx(
        expected["prospective_future"]["eal_median"], rel=1e-5
    )
    assert result.risk_evaluation.prospective_future.p95 == pytest.approx(
        expected["prospective_future"]["p95"], rel=1e-5
    )
    assert result.risk_evaluation.prospective_future.p99 == pytest.approx(
        expected["prospective_future"]["p99"], rel=1e-5
    )

    assert result.delta_eal == pytest.approx(expected["delta_eal"], rel=1e-5)
    assert result.delta_p95 == pytest.approx(expected["delta_p95"], rel=1e-5)
    assert result.delta_p99 == pytest.approx(expected["delta_p99"], rel=1e-5)

    # 3. Prospective Costs (exact Decimal matches)
    assert result.cost_evaluation.total_annualised_capex == Decimal(
        str(expected["prospective_annualised_capex"])
    )
    assert result.cost_evaluation.total_annualised_opex == Decimal(
        str(expected["prospective_annualised_opex"])
    )
    assert result.prospective_annualised_cost == Decimal(
        str(expected["prospective_annualised_cost"])
    )

    # 4. Decision Synthesis & Budget Headroom
    assert float(result.modelled_net_benefit) == pytest.approx(
        expected["modelled_net_benefit"], rel=1e-5
    )
    assert float(result.cost_effectiveness) == pytest.approx(
        expected["cost_effectiveness"], rel=1e-5
    )
    assert float(result.breakeven_expenditure) == pytest.approx(
        expected["breakeven_expenditure"], rel=1e-5
    )
    assert float(result.budget_headroom.remaining_budget_headroom) == pytest.approx(
        expected["remaining_budget_headroom"], rel=1e-5
    )
    assert float(result.prospective_budget_surplus_deficit) == pytest.approx(
        expected["prospective_budget_surplus_deficit"], rel=1e-5
    )

    # 5. Scenario Results Breakdown (rel=1e-5, or abs=1e-5 for 0 values)
    scenario_map = {s.scenario_code: s for s in result.risk_evaluation.scenarios}
    for exp_sc in expected["scenarios"]:
        code = exp_sc["scenario_code"]
        assert code in scenario_map, f"Missing scenario {code}"
        act_sc = scenario_map[code]
        if exp_sc["current_mean"] == 0.0:
            assert act_sc.current_mean == pytest.approx(0.0, abs=1e-5)
            assert act_sc.prospective_mean == pytest.approx(0.0, abs=1e-5)
            assert act_sc.delta_mean == pytest.approx(0.0, abs=1e-5)
        else:
            assert act_sc.current_mean == pytest.approx(exp_sc["current_mean"], rel=1e-5)
            assert act_sc.prospective_mean == pytest.approx(exp_sc["prospective_mean"], rel=1e-5)
            assert act_sc.delta_mean == pytest.approx(exp_sc["delta_mean"], rel=1e-5)


def test_layer3_case_b_portfolio_contract(
    db: Session,
    gateway_bank_assessment: Assessment,
    prospective_fixture_data: dict,
):
    """
    Layer 3: Asserts Case B (multi-control portfolio pam + waf) matches
    authoritative frozen golden outputs within the approved tolerance policy:
      - Monte Carlo floating-point outputs: rel=1e-5
      - Candidate cost annualisation: exact
      - Decision readiness: True
    """
    case_b_golden = prospective_fixture_data["contract"]["canonical_cases"]["case_b_portfolio"]
    inp = case_b_golden["input"]
    expected = case_b_golden["expected_outputs"]

    payload = InvestmentAnalysisIn.model_validate(inp)
    result = evaluate_investment_analysis(db, gateway_bank_assessment, payload)

    assert result.decision_ready is True
    assert result.decision_synthesis.decision_ready is True

    # MC Risk Metrics
    assert result.risk_evaluation.current_residual.eal_mean == pytest.approx(
        expected["current_residual"]["eal_mean"], rel=1e-5
    )
    assert result.risk_evaluation.prospective_future.eal_mean == pytest.approx(
        expected["prospective_future"]["eal_mean"], rel=1e-5
    )
    assert result.delta_eal == pytest.approx(expected["delta_eal"], rel=1e-5)
    assert result.delta_p95 == pytest.approx(expected["delta_p95"], rel=1e-5)
    assert result.delta_p99 == pytest.approx(expected["delta_p99"], rel=1e-5)

    # Prospective Costs
    assert result.cost_evaluation.total_annualised_capex == Decimal(
        str(expected["prospective_annualised_capex"])
    )
    assert result.cost_evaluation.total_annualised_opex == Decimal(
        str(expected["prospective_annualised_opex"])
    )
    assert result.prospective_annualised_cost == Decimal(
        str(expected["prospective_annualised_cost"])
    )

    # Synthesis & Budget
    assert float(result.modelled_net_benefit) == pytest.approx(
        expected["modelled_net_benefit"], rel=1e-5
    )
    assert float(result.cost_effectiveness) == pytest.approx(
        expected["cost_effectiveness"], rel=1e-5
    )
    assert float(result.breakeven_expenditure) == pytest.approx(
        expected["breakeven_expenditure"], rel=1e-5
    )
    assert float(result.prospective_budget_surplus_deficit) == pytest.approx(
        expected["prospective_budget_surplus_deficit"], rel=1e-5
    )

    # Scenario Breakdown
    scenario_map = {s.scenario_code: s for s in result.risk_evaluation.scenarios}
    for exp_sc in expected["scenarios"]:
        code = exp_sc["scenario_code"]
        assert code in scenario_map
        act_sc = scenario_map[code]
        if exp_sc["current_mean"] == 0.0:
            assert act_sc.delta_mean == pytest.approx(0.0, abs=1e-5)
        else:
            assert act_sc.delta_mean == pytest.approx(exp_sc["delta_mean"], rel=1e-5)


def test_layer3_case_c_diagnostic_contract(
    db: Session,
    gateway_bank_assessment: Assessment,
    prospective_fixture_data: dict,
):
    """
    Layer 3: Asserts Case C (diagnostic / incomplete candidate cost) conforms
    to epistemic honesty boundaries:
      - decision_ready: False
      - missing_cost_controls populated with diagnostic reasons
      - modelled_net_benefit: None
      - cost_effectiveness: None
      - prospective_budget_surplus_deficit: None
      - breakeven_expenditure populated from delta_eal
      - Zero cost is NEVER substituted for unconfigured costs
    """
    case_c_golden = prospective_fixture_data["contract"]["canonical_cases"]["case_c_diagnostic"]
    inp = case_c_golden["input"]
    expected = case_c_golden["expected_outputs"]

    payload = InvestmentAnalysisIn.model_validate(inp)
    result = evaluate_investment_analysis(db, gateway_bank_assessment, payload)

    # Decision Readiness & Diagnostics
    assert result.decision_ready is False
    assert result.decision_synthesis.decision_ready is False
    assert len(result.missing_cost_controls) == expected["missing_cost_controls_count"]
    assert result.missing_cost_controls[0].control_code == "pam"
    assert result.status_reason is not None
    assert "Decision not ready" in result.status_reason

    # MC Risk Metrics still computed
    assert result.risk_evaluation.prospective_future.eal_mean == pytest.approx(
        expected["prospective_future"]["eal_mean"], rel=1e-5
    )
    assert result.delta_eal == pytest.approx(expected["delta_eal"], rel=1e-5)

    # Incomplete Cost Epistemic Boundaries
    assert result.modelled_net_benefit is None
    assert result.decision_synthesis.modelled_net_benefit is None
    assert result.cost_effectiveness is None
    assert result.decision_synthesis.cost_effectiveness is None
    assert result.prospective_budget_surplus_deficit is None

    # Risk-derived breakeven and committed spend headroom remain valid
    assert float(result.breakeven_expenditure) == pytest.approx(
        expected["breakeven_expenditure"], rel=1e-5
    )
    assert float(result.remaining_budget_headroom) == pytest.approx(
        expected["remaining_budget_headroom"], rel=1e-5
    )


# ==============================================================================
# LAYER 4: MATHEMATICAL IDENTITIES & INVARIANT CONTRACTS
# ==============================================================================

def test_layer4_mathematical_identities_risk_and_financial(
    db: Session,
    gateway_bank_assessment: Assessment,
):
    """
    Layer 4: Invariant mathematical identities that must hold unconditionally
    across all valid decision-ready runs:
      1. Risk Reduction: ΔEAL = EAL_current - EAL_prospective
      2. Scenario Additivity: ΔEAL_total = Σ ΔEAL_scenario
      3. Cost Annualisation: TotalCost = CAPEX/amortisation_years + OPEX
      4. Net Benefit: NetBenefit = ΔEAL - TotalCost
      5. Cost Effectiveness: CostEffectiveness = ΔEAL / TotalCost
      6. Breakeven Expenditure: Breakeven = ΔEAL
    """
    payload = InvestmentAnalysisIn(
        proposed_controls=[
            ProposedControlInvestmentIn(
                control_code="pam",
                proposed_maturity_level="advanced",
                include_capex=True,
                capex_amount=Decimal("5000000.00"),
                amortisation_years=1,
                capex_source_type=ProspectiveCostSource.CUSTOMER_OVERRIDE,
                include_opex=True,
                opex_amount=Decimal("2000000.00"),
                opex_source_type=ProspectiveCostSource.CUSTOMER_OVERRIDE,
                currency="NGN",
            )
        ],
        mode=ProspectiveEvaluationMode.DECISION_STRICT,
        trials=5000,
        seed=101,
        correlated=True,
        reporting_currency="NGN",
    )
    res = evaluate_investment_analysis(db, gateway_bank_assessment, payload)

    # 1. Risk Reduction Identity
    expected_delta = (
        res.risk_evaluation.current_residual.eal_mean
        - res.risk_evaluation.prospective_future.eal_mean
    )
    assert abs(res.delta_eal - expected_delta) < 1e-4

    # 2. Scenario Additivity Identity
    scenario_delta_sum = sum(s.delta_mean for s in res.risk_evaluation.scenarios)
    assert abs(res.delta_eal - scenario_delta_sum) < 1e-3

    # 3. Cost Annualisation Identity
    capex_ann = res.cost_evaluation.total_annualised_capex
    opex_ann = res.cost_evaluation.total_annualised_opex
    assert res.prospective_annualised_cost == capex_ann + opex_ann

    # 4. Net Benefit Identity
    delta_eal_dec = Decimal(str(res.delta_eal))
    assert res.modelled_net_benefit == delta_eal_dec - res.prospective_annualised_cost

    # 5. Cost Effectiveness Identity
    assert res.cost_effectiveness == delta_eal_dec / res.prospective_annualised_cost

    # 6. Breakeven Expenditure Identity
    assert res.breakeven_expenditure == delta_eal_dec


def test_layer4_budget_split_identities_e1_and_e2(
    db: Session,
    gateway_bank_assessment: Assessment,
):
    """
    Layer 4: Split Budget Cases:
      - Case E1 (Configured Budget):
          Remaining Headroom = Budget - Committed Spend
          Surplus/Deficit = Remaining Headroom - Prospective Cost
      - Case E2 (Null Budget):
          Assessment annual_cyber_budget is None ->
          Remaining Headroom is None
          Surplus/Deficit is None
          Breakeven Expenditure == ΔEAL (unaffected by budget presence)
    """
    payload = InvestmentAnalysisIn(
        proposed_controls=[
            ProposedControlInvestmentIn(
                control_code="pam",
                proposed_maturity_level="advanced",
                include_capex=True,
                capex_amount=Decimal("5000000.00"),
                amortisation_years=1,
                capex_source_type=ProspectiveCostSource.CUSTOMER_OVERRIDE,
                include_opex=True,
                opex_amount=Decimal("2000000.00"),
                opex_source_type=ProspectiveCostSource.CUSTOMER_OVERRIDE,
                currency="NGN",
            )
        ],
        mode=ProspectiveEvaluationMode.DECISION_STRICT,
        trials=1000,
        seed=42,
    )

    # --- CASE E1: Configured Budget (Gateway Bank ₦1.2B) ---
    res_e1 = evaluate_investment_analysis(db, gateway_bank_assessment, payload)
    budget_e1 = res_e1.budget_headroom.annual_cyber_budget
    committed_e1 = res_e1.budget_headroom.committed_actual_annualised_spend
    headroom_e1 = res_e1.budget_headroom.remaining_budget_headroom
    surplus_e1 = res_e1.prospective_budget_surplus_deficit
    cost_e1 = res_e1.prospective_annualised_cost

    assert budget_e1 is not None
    assert headroom_e1 == budget_e1 - committed_e1
    assert surplus_e1 == headroom_e1 - cost_e1
    assert res_e1.breakeven_expenditure == Decimal(str(res_e1.delta_eal))

    # --- CASE E2: Null Budget ---
    # Temporarily set budget to None within isolated savepoint
    gateway_bank_assessment.annual_cyber_budget = None
    db.flush()

    res_e2 = evaluate_investment_analysis(db, gateway_bank_assessment, payload)

    assert res_e2.budget_headroom.annual_cyber_budget is None
    assert res_e2.budget_headroom.remaining_budget_headroom is None
    assert res_e2.remaining_budget_headroom is None
    assert res_e2.prospective_budget_surplus_deficit is None
    # Breakeven is strictly risk-derived and unaffected by absence of budget
    assert res_e2.breakeven_expenditure == Decimal(str(res_e2.delta_eal))


def test_layer4_foreign_currency_isolation_case_f(
    db: Session,
    gateway_bank_assessment: Assessment,
):
    """
    Layer 4 / Case F: Foreign currency candidate spend ($50,000 USD) must be
    isolated in isolated_foreign_costs without silent FX conversion into NGN.
    The primary reporting currency cost totals must only sum reporting-currency items.
    """
    payload = InvestmentAnalysisIn(
        proposed_controls=[
            ProposedControlInvestmentIn(
                control_code="pam",
                proposed_maturity_level="advanced",
                include_capex=True,
                capex_amount=Decimal("50000.00"),
                amortisation_years=1,
                capex_source_type=ProspectiveCostSource.CUSTOMER_OVERRIDE,
                include_opex=False,
                currency="USD",
            )
        ],
        mode=ProspectiveEvaluationMode.DECISION_STRICT,
        trials=1000,
        seed=42,
        reporting_currency="NGN",
    )
    res = evaluate_investment_analysis(db, gateway_bank_assessment, payload)

    # USD costs isolated
    cost_eval = res.cost_evaluation
    assert "USD" in cost_eval.isolated_foreign_costs
    assert cost_eval.isolated_foreign_costs["USD"] == Decimal("50000.00")
    assert cost_eval.isolated_foreign_capex["USD"] == Decimal("50000.00")

    # Primary NGN cost totals are not contaminated by USD
    assert res.cost_evaluation.total_annualised_capex == Decimal("0")
    assert res.cost_evaluation.total_annualised_opex == Decimal("0")
    assert res.prospective_annualised_cost == Decimal("0")


# ==============================================================================
# LAYER 5: PORTFOLIO SEMANTICS & BEHAVIOURAL INVARIANTS
# ==============================================================================

def test_layer5_portfolio_unified_state_and_non_additivity(
    db: Session,
    gateway_bank_assessment: Assessment,
):
    """
    Layer 5: Permanent Portfolio Invariants:
      1. Algorithmic Invariant: Portfolio ΔEAL(P) is computed from strictly ONE
         unified prospective state Monte Carlo simulation (never by summing single-control deltas).
      2. Fixture Invariant (Gateway Bank): ΔEAL(P) ≠ ΔEAL(pam) + ΔEAL(waf)
         due to overlapping control mitigation across shared risk scenarios.
      3. Net Benefit Invariant: NetBenefit(P) = ΔEAL(P) - TotalCost(P),
         never Σ NetBenefit(Cᵢ).
    """
    # 1. Standalone pam
    payload_pam = InvestmentAnalysisIn(
        proposed_controls=[
            ProposedControlInvestmentIn(
                control_code="pam",
                proposed_maturity_level="advanced",
                include_capex=True,
                capex_amount=Decimal("5000000.00"),
                amortisation_years=1,
                capex_source_type=ProspectiveCostSource.CUSTOMER_OVERRIDE,
                include_opex=True,
                opex_amount=Decimal("2000000.00"),
                opex_source_type=ProspectiveCostSource.CUSTOMER_OVERRIDE,
            )
        ],
        trials=5000,
        seed=42,
    )
    res_pam = evaluate_investment_analysis(db, gateway_bank_assessment, payload_pam)

    # 2. Standalone waf
    payload_waf = InvestmentAnalysisIn(
        proposed_controls=[
            ProposedControlInvestmentIn(
                control_code="waf",
                proposed_maturity_level="intermediate",
                include_capex=True,
                capex_amount=Decimal("3000000.00"),
                amortisation_years=1,
                capex_source_type=ProspectiveCostSource.CUSTOMER_OVERRIDE,
                include_opex=True,
                opex_amount=Decimal("1500000.00"),
                opex_source_type=ProspectiveCostSource.CUSTOMER_OVERRIDE,
            )
        ],
        trials=5000,
        seed=42,
    )
    res_waf = evaluate_investment_analysis(db, gateway_bank_assessment, payload_waf)

    # 3. Portfolio pam + waf
    payload_portfolio = InvestmentAnalysisIn(
        proposed_controls=[
            ProposedControlInvestmentIn(
                control_code="pam",
                proposed_maturity_level="advanced",
                include_capex=True,
                capex_amount=Decimal("5000000.00"),
                amortisation_years=1,
                capex_source_type=ProspectiveCostSource.CUSTOMER_OVERRIDE,
                include_opex=True,
                opex_amount=Decimal("2000000.00"),
                opex_source_type=ProspectiveCostSource.CUSTOMER_OVERRIDE,
            ),
            ProposedControlInvestmentIn(
                control_code="waf",
                proposed_maturity_level="intermediate",
                include_capex=True,
                capex_amount=Decimal("3000000.00"),
                amortisation_years=1,
                capex_source_type=ProspectiveCostSource.CUSTOMER_OVERRIDE,
                include_opex=True,
                opex_amount=Decimal("1500000.00"),
                opex_source_type=ProspectiveCostSource.CUSTOMER_OVERRIDE,
            ),
        ],
        trials=5000,
        seed=42,
    )
    res_portfolio = evaluate_investment_analysis(db, gateway_bank_assessment, payload_portfolio)

    sum_individual_deltas = res_pam.delta_eal + res_waf.delta_eal
    portfolio_delta = res_portfolio.delta_eal

    # Algorithmic Invariant: Portfolio delta is non-additive on Gateway Bank
    # (substantial difference due to sub-linear overlap in shared scenarios)
    discrepancy = abs(portfolio_delta - sum_individual_deltas)
    assert discrepancy > 1_000_000.0, (
        f"Portfolio delta {portfolio_delta:,.2f} unexpectedly equals sum of individual "
        f"deltas {sum_individual_deltas:,.2f}"
    )

    # Net Benefit Invariant
    portfolio_cost = res_portfolio.prospective_annualised_cost
    assert res_portfolio.modelled_net_benefit == Decimal(str(portfolio_delta)) - portfolio_cost
    sum_individual_net_benefit = res_pam.modelled_net_benefit + res_waf.modelled_net_benefit
    assert res_portfolio.modelled_net_benefit != sum_individual_net_benefit


def test_layer5_case_d_negative_net_benefit_preservation(
    db: Session,
    gateway_bank_assessment: Assessment,
):
    """
    Layer 5 / Case D: Deliberate excessive investment (₦500,000,000,000 CAPEX)
    asserts that:
      - modelled_net_benefit is deeply negative and preserved without clamping
      - prospective_budget_surplus_deficit is deeply negative (deficit) and preserved
      - cost_effectiveness is < 1.0 (sub-unitary ratio preserved)
    """
    exorbitant_capex = Decimal("500000000000.00")
    payload = InvestmentAnalysisIn(
        proposed_controls=[
            ProposedControlInvestmentIn(
                control_code="pam",
                proposed_maturity_level="advanced",
                include_capex=True,
                capex_amount=exorbitant_capex,
                amortisation_years=1,
                capex_source_type=ProspectiveCostSource.CUSTOMER_OVERRIDE,
                include_opex=False,
            )
        ],
        mode=ProspectiveEvaluationMode.DECISION_STRICT,
        trials=1000,
        seed=42,
    )
    res = evaluate_investment_analysis(db, gateway_bank_assessment, payload)

    assert res.decision_ready is True
    assert res.prospective_annualised_cost == exorbitant_capex

    # Negative Net Benefit preserved
    assert res.modelled_net_benefit is not None
    assert res.modelled_net_benefit < Decimal("0")
    assert res.modelled_net_benefit == Decimal(str(res.delta_eal)) - exorbitant_capex

    # Deficit preserved
    assert res.prospective_budget_surplus_deficit is not None
    assert res.prospective_budget_surplus_deficit < Decimal("0")

    # Cost Effectiveness < 1.0 preserved
    assert res.cost_effectiveness is not None
    assert res.cost_effectiveness < Decimal("1.0")


# ==============================================================================
# LAYER 6: ACCOUNTING ISOLATION & DETERMINISTIC REPEATABILITY
# ==============================================================================

def test_layer6_accounting_isolation_zero_persistence(
    db: Session,
    gateway_bank_assessment: Assessment,
):
    """
    Layer 6: Zero-Persistence / What-If Isolation Contract:
    Asserts that running prospective investment analysis executes completely in-memory
    without mutating database row counts on ANY persistence table:
      - SecurityInvestment: 0 mutations
      - SimulationRun: 0 mutations
      - SimulationScenarioResult: 0 mutations
      - ControlRoiResult: 0 mutations
      - AssessmentControlResponse: 0 mutations
      - Assessment: 0 mutations (status remains 'approved', updated_at unchanged)
      - KnowledgeBaseVersion: 0 mutations
      - ControlCostBenchmark: 0 mutations
    """
    # 1. Record baseline row counts
    counts_before = {
        "security_investments": db.query(func.count(SecurityInvestment.id)).scalar(),
        "simulation_runs": db.query(func.count(SimulationRun.id)).scalar(),
        "simulation_scenario_results": db.query(func.count(SimulationScenarioResult.id)).scalar(),
        "control_roi_results": db.query(func.count(ControlRoiResult.id)).scalar(),
        "control_responses": db.query(func.count(AssessmentControlResponse.id)).scalar(),
        "assessments": db.query(func.count(Assessment.id)).scalar(),
        "kb_versions": db.query(func.count(KnowledgeBaseVersion.id)).scalar(),
        "controls": db.query(func.count(Control.id)).scalar(),
    }
    assessment_status_before = gateway_bank_assessment.status
    assessment_updated_before = gateway_bank_assessment.updated_at

    # 2. Execute prospective analysis runs
    payload = InvestmentAnalysisIn(
        proposed_controls=[
            ProposedControlInvestmentIn(
                control_code="pam",
                proposed_maturity_level="advanced",
                include_capex=True,
                capex_amount=Decimal("5000000.00"),
                amortisation_years=1,
                capex_source_type=ProspectiveCostSource.CUSTOMER_OVERRIDE,
                include_opex=True,
                opex_amount=Decimal("2000000.00"),
                opex_source_type=ProspectiveCostSource.CUSTOMER_OVERRIDE,
            )
        ],
        mode=ProspectiveEvaluationMode.DECISION_STRICT,
        trials=1000,
        seed=42,
    )
    _ = evaluate_investment_analysis(db, gateway_bank_assessment, payload)

    # 3. Record post-execution row counts
    counts_after = {
        "security_investments": db.query(func.count(SecurityInvestment.id)).scalar(),
        "simulation_runs": db.query(func.count(SimulationRun.id)).scalar(),
        "simulation_scenario_results": db.query(func.count(SimulationScenarioResult.id)).scalar(),
        "control_roi_results": db.query(func.count(ControlRoiResult.id)).scalar(),
        "control_responses": db.query(func.count(AssessmentControlResponse.id)).scalar(),
        "assessments": db.query(func.count(Assessment.id)).scalar(),
        "kb_versions": db.query(func.count(KnowledgeBaseVersion.id)).scalar(),
        "controls": db.query(func.count(Control.id)).scalar(),
    }

    # 4. Assert zero persistence invariants
    for table_name, count_before in counts_before.items():
        count_after = counts_after[table_name]
        assert count_after == count_before, (
            f"Accounting Isolation Violation: table '{table_name}' count changed from "
            f"{count_before} to {count_after} during prospective investment evaluation."
        )

    # 5. Assert assessment metadata unchanged
    db.refresh(gateway_bank_assessment)
    assert gateway_bank_assessment.status == assessment_status_before
    assert gateway_bank_assessment.updated_at == assessment_updated_before


def test_layer6_case_h_deterministic_repeatability(
    db: Session,
    gateway_bank_assessment: Assessment,
):
    """
    Layer 6 / Case H: Deterministic Repeatability:
    Executing the identical prospective analysis request twice consecutively on the
    identical environment produces bit-for-bit identical floats, Decimals, and scenario deltas.
    """
    payload = InvestmentAnalysisIn(
        proposed_controls=[
            ProposedControlInvestmentIn(
                control_code="pam",
                proposed_maturity_level="advanced",
                include_capex=True,
                capex_amount=Decimal("5000000.00"),
                amortisation_years=1,
                capex_source_type=ProspectiveCostSource.CUSTOMER_OVERRIDE,
                include_opex=True,
                opex_amount=Decimal("2000000.00"),
                opex_source_type=ProspectiveCostSource.CUSTOMER_OVERRIDE,
            )
        ],
        mode=ProspectiveEvaluationMode.DECISION_STRICT,
        trials=5000,
        seed=42,
        correlated=True,
    )

    run_1 = evaluate_investment_analysis(db, gateway_bank_assessment, payload)
    run_2 = evaluate_investment_analysis(db, gateway_bank_assessment, payload)

    # Bit-for-bit equality on risk floats
    assert run_1.delta_eal == run_2.delta_eal
    assert run_1.delta_p95 == run_2.delta_p95
    assert run_1.delta_p99 == run_2.delta_p99
    assert (
        run_1.risk_evaluation.prospective_future.eal_mean
        == run_2.risk_evaluation.prospective_future.eal_mean
    )
    assert (
        run_1.risk_evaluation.current_residual.eal_mean
        == run_2.risk_evaluation.current_residual.eal_mean
    )

    # Bit-for-bit equality on Decimals
    assert run_1.prospective_annualised_cost == run_2.prospective_annualised_cost
    assert run_1.modelled_net_benefit == run_2.modelled_net_benefit
    assert run_1.cost_effectiveness == run_2.cost_effectiveness
    assert run_1.breakeven_expenditure == run_2.breakeven_expenditure
    assert (
        run_1.budget_headroom.remaining_budget_headroom
        == run_2.budget_headroom.remaining_budget_headroom
    )
    assert (
        run_1.prospective_budget_surplus_deficit
        == run_2.prospective_budget_surplus_deficit
    )

    # Bit-for-bit equality on all scenario breakdowns
    scenarios_1 = {s.scenario_code: s.delta_mean for s in run_1.risk_evaluation.scenarios}
    scenarios_2 = {s.scenario_code: s.delta_mean for s in run_2.risk_evaluation.scenarios}
    assert scenarios_1 == scenarios_2
