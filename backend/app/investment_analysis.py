"""
Investment Analysis Decision Synthesis & Budget Headroom API (QUAN-64).

Synthesizes prospective risk reduction (QUAN-62) and prospective candidate costs (QUAN-63)
with organisation-recorded actual expenditures (QUAN-54) and cyber budget into
executive decision-support metrics and exposed REST API endpoints.

Answers the foundational business and analytical question:
    "If we make this proposed security investment, what financial risk reduction could it produce,
    what would it cost annually, what is the resulting Net Benefit, how cost-effective is it,
    and how does it affect our remaining cyber budget?"

Core Decision & Financial Mathematics:
1. Risk Reduction Metrics:
       ΔEAL = Current Residual EAL − Prospective Future EAL
       ΔP95 = Current Residual P95 − Prospective Future P95
       ΔP99 = Current Residual P99 − Prospective Future P99
   Strict Epistemic Guardrail:
       Negative deltas are NEVER clamped. If prospective posture increases exposure,
       the negative delta is strictly preserved.
2. Prospective Annualised Cost:
       Cprospective = QUAN-63 total_annualised_cost
   Strict Epistemic Guardrail:
       Never recalculate CAPEX/OPEX; reuse QUAN-63 evaluated totals directly.
3. Net Benefit:
       Net Benefit = ΔEAL − Cprospective
   Strict Epistemic Guardrail:
       Negative Net Benefit is NEVER clamped.
4. Cost Effectiveness:
       Cost Effectiveness = ΔEAL / Cprospective
   Strict Epistemic Guardrail:
       If Cprospective == 0, Cost Effectiveness is strictly None.
5. Maximum Justifiable Expenditure / Breakeven:
       Breakeven = ΔEAL
   (The prospective annualised spend at which Net Benefit reaches exactly zero).
6. Budget Headroom:
       Committed Actual Spend = SUM(annualised actual SecurityInvestment)
       where is_reference_cost == False and currency == reporting_currency.
       Reference costs are strictly excluded.
       Remaining Budget Headroom = Annual Cyber Budget − Committed Actual Spend
       Prospective Budget Surplus/Deficit = Remaining Budget Headroom − Prospective Annualised Cost
   Strict Epistemic Guardrail:
       If Annual Cyber Budget is None, remaining_budget_headroom and prospective_budget_surplus_deficit
       are strictly None (never substitute zero).
       Negative headroom and negative surplus/deficit are preserved without clamping.
7. Portfolio Non-Additivity Rule:
       A portfolio of proposed controls is evaluated as ONE unified future security state
       and ONE Monte Carlo simulation (QUAN-62). Individual control deltas are NEVER summed.
8. Currency Isolation:
       No silent FX conversion. Non-matching currencies for both actual spend and prospective
       costs are isolated in separate dictionaries.
9. Transient What-If Execution:
       Zero database mutations. Never create SecurityInvestment rows, proposal records, or modify
       Assessment/Control records.
"""
from __future__ import annotations

import logging
import uuid
from datetime import date
from decimal import Decimal
from typing import Any, Sequence

from pydantic import BaseModel, Field, field_validator
from sqlalchemy.orm import Session

from app.assessment_models import Assessment
from app.investment_models import SecurityInvestment
from app.investments import list_investments
from app.programme_value import annualise_investment
from app.prospective_cost import (
    IncompleteCostDenominatorError,
    MissingCostDiagnostic,
    ProposedControlCostInput,
    ProspectiveCostEvaluationResult,
    ProspectiveCostItem,
    ProspectiveControlCostSummary,
    ProspectiveCostSource,
    ProspectiveEvaluationMode,
    evaluate_prospective_costs,
    to_decimal,
)
from app.prospective_risk import (
    AssessmentNotApprovedError,
    DEFAULT_CORRELATED,
    DEFAULT_SEED,
    DEFAULT_TRIALS,
    REPORTING_CURRENCY_DEFAULT,
    ProposedControlMaturity,
    ProspectiveRiskEvaluationResult,
    evaluate_prospective_risk,
)
from app.schemas import (
    BudgetHeadroomOut,
    DecisionSynthesisOut,
    InvestmentAnalysisIn,
    InvestmentAnalysisOut,
    ProposedControlInvestmentIn,
)

logger = logging.getLogger(__name__)


# =========================================================================
# Domain Exceptions
# =========================================================================

class InvestmentAnalysisError(Exception):
    """Base exception for Investment Analysis domain errors."""
    pass


# =========================================================================
# Pure Decision & Synthesis Mathematics (Slice 64.1)
# =========================================================================

def calculate_delta_eal(current_residual_eal: float, prospective_future_eal: float) -> float:
    """
    Computes ΔEAL:
        ΔEAL = current residual EAL − prospective future EAL
    Does NOT clamp negative deltas.
    """
    return float(current_residual_eal) - float(prospective_future_eal)


def calculate_delta_p95(current_p95: float, prospective_p95: float) -> float:
    """
    Computes ΔP95:
        ΔP95 = current residual P95 − prospective future P95
    Does NOT clamp negative deltas.
    """
    return float(current_p95) - float(prospective_p95)


def calculate_delta_p99(current_p99: float, prospective_p99: float) -> float:
    """
    Computes ΔP99:
        ΔP99 = current residual P99 − prospective future P99
    Does NOT clamp negative deltas.
    """
    return float(current_p99) - float(prospective_p99)


def calculate_net_benefit(
    delta_eal: Decimal | float | int | str,
    prospective_annualised_cost: Decimal | float | int | str,
) -> Decimal:
    """
    Computes Net Benefit:
        Net Benefit = ΔEAL − Cprospective
    Preserves Decimal precision. Does NOT clamp negative Net Benefit.
    """
    d_eal = to_decimal(delta_eal)
    d_cost = to_decimal(prospective_annualised_cost)
    return d_eal - d_cost


def calculate_cost_effectiveness(
    delta_eal: Decimal | float | int | str,
    prospective_annualised_cost: Decimal | float | int | str,
) -> Decimal | None:
    """
    Computes Cost Effectiveness:
        Cost Effectiveness = ΔEAL / Cprospective
    If Cprospective == 0, returns None.
    Preserves Decimal precision.
    """
    d_cost = to_decimal(prospective_annualised_cost)
    if d_cost is None or d_cost == Decimal("0"):
        return None
    d_eal = to_decimal(delta_eal)
    if d_eal is None:
        return None
    return d_eal / d_cost


def calculate_breakeven_expenditure(delta_eal: Decimal | float | int | str) -> Decimal:
    """
    Computes Breakeven / Maximum Justifiable Expenditure:
        Breakeven = ΔEAL
    (The prospective annualised spend at which Net Benefit reaches exactly zero).
    Preserves Decimal precision.
    """
    return to_decimal(delta_eal)


def calculate_remaining_budget_headroom(
    annual_cyber_budget: Decimal | float | int | str | None,
    committed_actual_spend: Decimal | float | int | str,
) -> Decimal | None:
    """
    Computes Remaining Budget Headroom:
        Remaining Budget Headroom = Annual Cyber Budget − Committed Actual Annualised Spend
    If annual_cyber_budget is None:
        returns None (never substitute zero).
    Preserves negative headroom if committed actual spend exceeds budget in full Decimal precision.
    """
    if annual_cyber_budget is None:
        return None
    d_budget = to_decimal(annual_cyber_budget)
    d_spend = to_decimal(committed_actual_spend)
    return d_budget - d_spend


def calculate_prospective_budget_surplus_deficit(
    remaining_budget_headroom: Decimal | float | int | str | None,
    prospective_annualised_cost: Decimal | float | int | str | None,
) -> Decimal | None:
    """
    Computes Prospective Budget Surplus/Deficit:
        Prospective Budget Surplus/Deficit = Remaining Budget Headroom − Prospective Annualised Cost
    If remaining_budget_headroom or prospective_annualised_cost is None:
        returns None.
    Preserves negative values (deficits) without clamping in full Decimal precision.
    """
    if remaining_budget_headroom is None or prospective_annualised_cost is None:
        return None
    d_headroom = to_decimal(remaining_budget_headroom)
    d_cost = to_decimal(prospective_annualised_cost)
    return d_headroom - d_cost


# Schemas and contracts are canonically defined in app.schemas:
# - ProposedControlInvestmentIn
# - InvestmentAnalysisIn
# - BudgetHeadroomOut
# - DecisionSynthesisOut
# - InvestmentAnalysisOut


# =========================================================================
# Domain Orchestration (Slice 64.2 & 64.3)
# =========================================================================

def evaluate_investment_analysis(
    db: Session,
    assessment: Assessment,
    payload: InvestmentAnalysisIn,
) -> InvestmentAnalysisOut:
    """
    Domain service orchestrating QUAN-62 prospective risk simulation and QUAN-63 prospective
    cost evaluation with actual assessment budget headroom into a unified decision response.

    Strict Epistemic & Domain Guarantees:
    1. Zero persistence / What-If transience:
       No proposals, SecurityInvestments, or Assessment modifications are ever persisted.
    2. Single unified portfolio simulation:
       One proposed future state -> one QUAN-62 Monte Carlo run -> one portfolio risk result.
       Never sums individual control deltas.
    3. Review Gate enforcement:
       Assessment must be in 'approved' status. Unapproved assessments raise AssessmentNotApprovedError.
    4. Symmetrical currency handling:
       Non-matching actual and prospective expenditures are isolated; no silent FX conversion.
    5. Headroom & surplus/deficit honesty:
       NULL budget produces NULL headroom and surplus/deficit. Negative headroom preserved.
    """
    # 1. Review Gate check
    if assessment.status != "approved":
        raise AssessmentNotApprovedError(
            f"Assessment {assessment.id} has unapproved status '{assessment.status}'. "
            "Prospective investment analysis requires an approved assessment."
        )

    reporting_curr = payload.reporting_currency.upper()

    # 2. Map Proposed Controls to QUAN-62 & QUAN-63 Inputs
    proposed_risk_items: list[ProposedControlMaturity] = []
    proposed_cost_items: list[ProposedControlCostInput] = []

    for item in payload.proposed_controls:
        # Risk item (maturity change)
        proposed_risk_items.append(
            ProposedControlMaturity(
                control_code=item.control_code,
                proposed_maturity_level=item.proposed_maturity_level,
            )
        )

        # Cost item (candidate cost)
        capex_src = item.capex_source_type or item.source_type
        capex_ref = item.capex_source_reference or item.source_reference
        capex_reason = item.capex_override_reason or item.override_reason

        opex_src = item.opex_source_type or item.source_type
        opex_ref = item.opex_source_reference or item.source_reference
        opex_reason = item.opex_override_reason or item.override_reason

        proposed_cost_items.append(
            ProposedControlCostInput(
                control_code=item.control_code,
                amortisation_years=item.amortisation_years,
                period_start=item.period_start,
                period_end=item.period_end,
                include_capex=item.include_capex,
                capex_amount=item.capex_amount,
                capex_source_type=capex_src,
                capex_source_reference=capex_ref,
                capex_override_reason=capex_reason,
                include_opex=item.include_opex,
                opex_amount=item.opex_amount,
                opex_source_type=opex_src,
                opex_source_reference=opex_ref,
                opex_override_reason=opex_reason,
                currency=item.currency or reporting_curr,
            )
        )

    # 3. Upstream Execution: QUAN-62 Prospective Risk Orchestration
    # Strictly ONE Monte Carlo execution representing the entire unified portfolio
    risk_result: ProspectiveRiskEvaluationResult = evaluate_prospective_risk(
        db=db,
        assessment=assessment,
        proposal=proposed_risk_items,
        trials=payload.trials,
        seed=payload.seed,
        correlated=payload.correlated,
        reporting_currency=reporting_curr,
    )

    # 4. Upstream Execution: QUAN-63 Prospective Cost Engine
    cost_result: ProspectiveCostEvaluationResult = evaluate_prospective_costs(
        db=db,
        assessment=assessment,
        proposed_controls=proposed_cost_items,
        mode=payload.mode,
        reporting_currency=reporting_curr,
        raise_on_incomplete=(payload.mode == ProspectiveEvaluationMode.DECISION_STRICT),
    )

    # 5. Upstream Execution: Actual Investments & Budget Headroom (QUAN-54 & ADR-018)
    all_investments: list[SecurityInvestment] = list_investments(db, assessment)

    committed_actual_annualised_spend = Decimal("0")
    actual_investments_count = 0
    reference_investments_count = 0
    non_matching_annualised_actual_spend: dict[str, Decimal] = {}

    for inv in all_investments:
        if inv.is_reference_cost:
            reference_investments_count += 1
            continue

        actual_investments_count += 1
        inv_curr = inv.currency.upper()
        ann_spend = to_decimal(annualise_investment(inv))

        if inv_curr == reporting_curr:
            committed_actual_annualised_spend += ann_spend
        else:
            non_matching_annualised_actual_spend[inv_curr] = (
                non_matching_annualised_actual_spend.get(inv_curr, Decimal("0")) + ann_spend
            )

    annual_budget = to_decimal(assessment.annual_cyber_budget) if assessment.annual_cyber_budget is not None else None
    remaining_budget_headroom = calculate_remaining_budget_headroom(
        annual_cyber_budget=annual_budget,
        committed_actual_spend=committed_actual_annualised_spend,
    )

    # 6. Decision Readiness & Synthesis Evaluation
    is_cost_ready = cost_result.is_decision_ready
    is_decision_ready = is_cost_ready

    status_reason: str | None = None
    if not is_decision_ready:
        missing_count = len(cost_result.missing_cost_controls)
        status_reason = (
            f"Decision not ready: {missing_count} proposed control(s) lack complete "
            "prospective cost benchmarks or overrides."
        )

    delta_eal = risk_result.delta_eal
    delta_p95 = risk_result.delta_p95
    delta_p99 = risk_result.delta_p99

    # Explicit conversion of float risk metrics from QUAN-62 to Decimal at the financial synthesis boundary
    delta_eal_dec = Decimal(str(delta_eal))
    prospective_annualised_cost = cost_result.total_annualised_cost
    breakeven_expenditure = calculate_breakeven_expenditure(delta_eal_dec)

    if is_decision_ready:
        modelled_net_benefit = calculate_net_benefit(delta_eal_dec, prospective_annualised_cost)
        cost_effectiveness = calculate_cost_effectiveness(delta_eal_dec, prospective_annualised_cost)
        prospective_budget_surplus_deficit = calculate_prospective_budget_surplus_deficit(
            remaining_budget_headroom=remaining_budget_headroom,
            prospective_annualised_cost=prospective_annualised_cost,
        )
    else:
        modelled_net_benefit = None
        cost_effectiveness = None
        prospective_budget_surplus_deficit = None

    # 7. Assemble Structured Response
    budget_headroom_out = BudgetHeadroomOut(
        annual_cyber_budget=annual_budget,
        committed_actual_annualised_spend=committed_actual_annualised_spend,
        remaining_budget_headroom=remaining_budget_headroom,
        prospective_budget_surplus_deficit=prospective_budget_surplus_deficit,
        actual_investments_count=actual_investments_count,
        reference_investments_count=reference_investments_count,
        non_matching_annualised_actual_spend=non_matching_annualised_actual_spend,
    )

    decision_synthesis_out = DecisionSynthesisOut(
        decision_ready=is_decision_ready,
        modelled_net_benefit=modelled_net_benefit,
        cost_effectiveness=cost_effectiveness,
        breakeven_expenditure=breakeven_expenditure,
        status_reason=status_reason,
    )

    return InvestmentAnalysisOut(
        assessment_id=assessment.id,
        knowledge_base_version_id=risk_result.knowledge_base_version_id,
        reporting_currency=reporting_curr,
        mode=payload.mode,
        decision_ready=is_decision_ready,
        is_cached=risk_result.is_cached,
        delta_eal=delta_eal,
        delta_p95=delta_p95,
        delta_p99=delta_p99,
        risk_evaluation=risk_result,
        prospective_annualised_cost=prospective_annualised_cost,
        cost_evaluation=cost_result,
        decision_synthesis=decision_synthesis_out,
        modelled_net_benefit=modelled_net_benefit,
        cost_effectiveness=cost_effectiveness,
        breakeven_expenditure=breakeven_expenditure,
        budget_headroom=budget_headroom_out,
        remaining_budget_headroom=remaining_budget_headroom,
        prospective_budget_surplus_deficit=prospective_budget_surplus_deficit,
        status_reason=status_reason,
        missing_cost_controls=cost_result.missing_cost_controls,
    )
