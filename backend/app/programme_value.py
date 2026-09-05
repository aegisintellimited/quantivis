"""
Programme Value domain service (QUAN-55).

Synthesizes authoritative simulation outputs from QUAN-53 with organisation-recorded
security investments from QUAN-54 into an executive financial comparison:
    Baseline EAL − Residual EAL = Estimated Financial Risk Reduction
    Estimated Financial Risk Reduction − Annualised Actual Security Investment = Modelled Net Programme Value
    Estimated Financial Risk Reduction ÷ Annualised Actual Security Investment = Cost Effectiveness

Strict Epistemic & Domain Boundaries:
1. Dynamic read-time calculation -- zero persisted derived metrics.
2. Gross of insurance / before insurance recovery (ADR-010).
3. No false causality / no control-level savings summing (ADR-009).
4. OPEX annualisation convention: amount * 365.25 / elapsed_days (exclusive period_end).
5. CAPEX annualisation convention: amount / amortisation_years.
6. Actual expenditure (is_reference_cost = False) isolated from reference costs (is_reference_cost = True).
7. Non-matching currencies isolated and never blended with the primary reporting currency (NGN).
8. Missing actual investment yields null for Net Programme Value and Cost Effectiveness,
   never zero-cost cybersecurity.
"""
from __future__ import annotations

import uuid
from datetime import date
from typing import TYPE_CHECKING

from sqlalchemy.orm import Session

from app.assessment_models import Assessment
from app.investment_models import SecurityInvestment
from app.investments import list_investments
from app.schemas import (
    ExposureMetrics,
    InvestmentSummary,
    ProgrammeValueMetrics,
    ProgrammeValueOut,
    RiskReductionMetrics,
)
from app.simulation_reader import (
    NoSimulationRunExistsError,
    SimulationRunOut,
    get_latest_simulation_run,
)

if TYPE_CHECKING:
    pass

REPORTING_CURRENCY_DEFAULT = "NGN"

QUALIFIER_TEXT = (
    "All figures are gross of insurance and before insurance recovery. "
    "Modelled economic comparison based on organisation-recorded security investments "
    "and calibrated risk simulations."
)


def calculate_opex_annualised(amount: float | int, period_start: date, period_end: date) -> float:
    """
    Annualises OPEX using the explicit 365.25 day annual run-rate normalisation convention.
    period_end is strictly an exclusive boundary: [period_start, period_end).
    """
    elapsed_days = (period_end - period_start).days
    if elapsed_days <= 0:
        raise ValueError(
            f"period_end ({period_end}) must be strictly after period_start ({period_start}) for OPEX annualisation."
        )
    return float(amount) * 365.25 / elapsed_days


def calculate_capex_annualised(amount: float | int, amortisation_years: int) -> float:
    """
    Annualises CAPEX using straight-line economic amortisation over asset lifetime.
    amortisation_years must be at least 1.
    """
    if amortisation_years < 1:
        raise ValueError(
            f"amortisation_years ({amortisation_years}) must be at least 1 for CAPEX annualisation."
        )
    return float(amount) / amortisation_years


def annualise_investment(inv: SecurityInvestment) -> float:
    """
    Computes the annualised expenditure rate for a single SecurityInvestment record.
    """
    cost_type = inv.cost_type.upper()
    amount = float(inv.amount)
    if cost_type == "OPEX":
        if inv.period_end is None:
            raise ValueError(f"SecurityInvestment {inv.id} is OPEX but has no period_end.")
        return calculate_opex_annualised(amount, inv.period_start, inv.period_end)
    elif cost_type == "CAPEX":
        if inv.amortisation_years is None or inv.amortisation_years < 1:
            raise ValueError(f"SecurityInvestment {inv.id} is CAPEX but has invalid amortisation_years.")
        return calculate_capex_annualised(amount, inv.amortisation_years)
    else:
        raise ValueError(f"Unknown cost_type '{cost_type}' for SecurityInvestment {inv.id}.")


def compute_programme_value(
    db: Session,
    assessment: Assessment,
    reporting_currency: str = REPORTING_CURRENCY_DEFAULT,
) -> ProgrammeValueOut:
    """
    Dynamically orchestrates simulation metrics and investment records for an assessment
    to generate the authoritative executive Programme Value response.
    """
    # 1. Read simulation run (QUAN-53)
    sim_run: SimulationRunOut | None = None
    has_simulation = False
    try:
        sim_run = get_latest_simulation_run(db, assessment)
        has_simulation = True
    except NoSimulationRunExistsError:
        has_simulation = False

    # 2. Exposure & Risk Reduction Assembly
    baseline_exposure: ExposureMetrics | None = None
    residual_exposure: ExposureMetrics | None = None
    risk_reduction: RiskReductionMetrics | None = None
    delta_eal: float | None = None

    if sim_run is not None:
        baseline_exposure = ExposureMetrics(
            eal_mean=sim_run.baseline_eal_mean,
            eal_median=sim_run.baseline_eal_median,
            p95=sim_run.baseline_p95,
            p99=sim_run.baseline_p99,
        )
        residual_exposure = ExposureMetrics(
            eal_mean=sim_run.eal_mean,
            eal_median=sim_run.eal_median,
            p95=sim_run.p95,
            p99=sim_run.p99,
        )

        if sim_run.baseline_eal_mean is not None and sim_run.eal_mean is not None:
            delta_eal = sim_run.baseline_eal_mean - sim_run.eal_mean

        delta_p95 = (
            sim_run.baseline_p95 - sim_run.p95
            if sim_run.baseline_p95 is not None and sim_run.p95 is not None
            else None
        )
        delta_p99 = (
            sim_run.baseline_p99 - sim_run.p99
            if sim_run.baseline_p99 is not None and sim_run.p99 is not None
            else None
        )

        risk_reduction = RiskReductionMetrics(
            estimated_financial_risk_reduction=delta_eal,
            estimated_financial_risk_reduction_eal_mean=delta_eal,
            delta_p95=delta_p95,
            delta_p99=delta_p99,
        )

    # 3. Read & Partition Investments (QUAN-54)
    all_investments = list_investments(db, assessment)

    actual_investments: list[SecurityInvestment] = []
    reference_investments: list[SecurityInvestment] = []

    for inv in all_investments:
        if inv.is_reference_cost:
            reference_investments.append(inv)
        else:
            actual_investments.append(inv)

    has_actual_investments = len(actual_investments) > 0

    # Matching vs Foreign Actual Investments
    matching_actual: list[SecurityInvestment] = []
    non_matching_annualised_actual_spend: dict[str, float] = {}

    for inv in actual_investments:
        inv_currency = inv.currency.upper()
        if inv_currency == reporting_currency.upper():
            matching_actual.append(inv)
        else:
            ann_amount = annualise_investment(inv)
            non_matching_annualised_actual_spend[inv_currency] = (
                non_matching_annualised_actual_spend.get(inv_currency, 0.0) + ann_amount
            )

    has_matching_actual_investments = len(matching_actual) > 0

    # Calculate Annualised Actual Totals for Matching Currency
    annualised_actual_opex = 0.0
    annualised_actual_capex = 0.0

    for inv in matching_actual:
        ann_amount = annualise_investment(inv)
        if inv.cost_type.upper() == "OPEX":
            annualised_actual_opex += ann_amount
        elif inv.cost_type.upper() == "CAPEX":
            annualised_actual_capex += ann_amount

    annualised_actual_investment = annualised_actual_opex + annualised_actual_capex

    # Reference Cost Aggregation Grouped by Currency
    annualised_reference_cost_by_currency: dict[str, float] = {}
    for inv in reference_investments:
        inv_currency = inv.currency.upper()
        ann_amount = annualise_investment(inv)
        annualised_reference_cost_by_currency[inv_currency] = (
            annualised_reference_cost_by_currency.get(inv_currency, 0.0) + ann_amount
        )

    investment_summary = InvestmentSummary(
        annualised_actual_opex=annualised_actual_opex,
        annualised_actual_capex=annualised_actual_capex,
        annualised_actual_investment=annualised_actual_investment,
        actual_investments_count=len(actual_investments),
        reference_investments_count=len(reference_investments),
        annualised_reference_cost_by_currency=annualised_reference_cost_by_currency,
        non_matching_annualised_actual_spend=non_matching_annualised_actual_spend,
    )

    # 4. Modelled Net Programme Value & Cost Effectiveness
    modelled_net_programme_value: float | None = None
    cost_effectiveness: float | None = None

    if (
        has_simulation
        and has_matching_actual_investments
        and delta_eal is not None
        and annualised_actual_investment > 0
    ):
        modelled_net_programme_value = delta_eal - annualised_actual_investment
        cost_effectiveness = delta_eal / annualised_actual_investment

    programme_value_metrics = ProgrammeValueMetrics(
        modelled_net_programme_value=modelled_net_programme_value,
        cost_effectiveness=cost_effectiveness,
        cost_effectiveness_ratio=cost_effectiveness,
        qualifier=QUALIFIER_TEXT,
    )

    return ProgrammeValueOut(
        assessment_id=assessment.id,
        reporting_currency=reporting_currency,
        has_simulation=has_simulation,
        has_actual_investments=has_actual_investments,
        has_matching_actual_investments=has_matching_actual_investments,
        simulation_run_id=sim_run.id if sim_run else None,
        simulation_completed_at=sim_run.completed_at if sim_run else None,
        baseline_exposure=baseline_exposure,
        residual_exposure=residual_exposure,
        risk_reduction=risk_reduction,
        investment_summary=investment_summary,
        programme_value=programme_value_metrics,
    )
