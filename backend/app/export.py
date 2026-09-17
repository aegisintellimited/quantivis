"""
Executive Export domain service (QUAN-68.1).

Authoritative assembly layer for executive board artifacts, regulatory packets,
and financial risk data exports.

Strict Epistemic & Domain Boundaries:
1. EXPORT/ASSEMBLY ONLY -- zero new analytical or financial calculation layer.
2. SOURCE OF TRUTH > CONVENIENCE: all metrics are assembled directly from
   authoritative backend services:
   - Retrospective Value Bridge: app.programme_value.compute_programme_value
   - Simulation Loss Percentiles & Scenarios: app.simulation_reader.get_latest_simulation_run
   - Control Domain Attribution: app.control_contribution.compute_control_contribution
   - Budget Headroom: app.investment_analysis.calculate_remaining_budget_headroom
   - Analytical Provenance: app.simulation_reader (QUAN-71 / ADR-022 quad envelope)
   - Recorded Investments: app.investments.list_investments
3. Strictly protected metrics (never independently calculated or re-derived):
   - ΔEAL
   - Modelled Net Programme Value
   - Cost Effectiveness
   - Budget Headroom
   - Control Contribution percentages
4. Single-table CSV output complying with RFC 4180 (CRLF line terminators, deterministic ordering).
5. Internal review notes are strictly excluded from all export representations.
"""
from __future__ import annotations

import csv
import io
import logging
from datetime import datetime, timezone
from decimal import Decimal
from typing import Any

from sqlalchemy.orm import Session

from app.assessment_models import Assessment, CalibrationReview
from app.control_contribution import compute_control_contribution
from app.investment_analysis import calculate_remaining_budget_headroom
from app.investments import list_investments
from app.knowledge_models import KnowledgeBaseVersion
from app.models import Organisation, User
from app.programme_value import compute_programme_value
from app.simulation_reader import (
    NoSimulationRunExistsError,
    SimulationRunOut,
    get_latest_simulation_run,
)

logger = logging.getLogger(__name__)


class ExportAssemblyError(Exception):
    """Raised when an authoritative analytical component required for export fails."""


def build_executive_export_json(assessment: Assessment, db: Session) -> dict[str, Any]:
    """
    Assembles a structured executive export envelope containing all authoritative
    risk, financial, investment, attribution, and provenance data for an assessment.
    """
    now_iso = datetime.now(timezone.utc).isoformat()

    # 1. Latest review metadata (excluding confidential review notes)
    latest_review = (
        db.query(CalibrationReview)
        .filter(CalibrationReview.assessment_id == assessment.id)
        .order_by(CalibrationReview.reviewed_at.desc())
        .first()
    )
    reviewed_by_name = None
    reviewed_at = None
    if latest_review:
        reviewer = db.get(User, latest_review.reviewed_by)
        reviewed_by_name = reviewer.full_name or reviewer.email if reviewer else None
        reviewed_at = latest_review.reviewed_at.isoformat() if latest_review.reviewed_at else None

    org = db.get(Organisation, assessment.organisation_id) if assessment.organisation_id else None
    organisation_name = org.name if org else None

    # 2. Assessment Profile Context
    assessment_data = {
        "id": str(assessment.id),
        "organisation_id": str(assessment.organisation_id),
        "organisation_name": organisation_name,
        "knowledge_base_version_id": str(assessment.knowledge_base_version_id),
        "status": assessment.status,
        "industry": assessment.industry,
        "country": assessment.country,
        "annual_revenue": float(assessment.annual_revenue) if assessment.annual_revenue is not None else None,
        "employees": assessment.employees,
        "customer_count": assessment.customer_count,
        "avg_revenue_per_day": float(assessment.avg_revenue_per_day) if assessment.avg_revenue_per_day is not None else None,
        "max_tolerable_outage_hours": float(assessment.max_tolerable_outage_hours) if assessment.max_tolerable_outage_hours is not None else None,
        "annual_cyber_budget": float(assessment.annual_cyber_budget) if assessment.annual_cyber_budget is not None else None,
        "business_units": assessment.business_units,
        "cloud_providers": assessment.cloud_providers,
        "critical_applications": assessment.critical_applications,
        "critical_third_parties": assessment.critical_third_parties,
        "regulatory_frameworks": assessment.regulatory_frameworks,
        "created_at": assessment.created_at.isoformat() if assessment.created_at else None,
        "updated_at": assessment.updated_at.isoformat() if assessment.updated_at else None,
        "reviewed_by_name": reviewed_by_name,
        "reviewed_at": reviewed_at,
    }

    # 3. Simulation Run & Percentiles
    try:
        simulation_run = get_latest_simulation_run(db, assessment)
    except NoSimulationRunExistsError:
        simulation_run = None

    simulation_data = None
    scenarios_data = []
    if simulation_run:
        simulation_data = {
            "id": str(simulation_run.id),
            "assessment_id": str(simulation_run.assessment_id),
            "status": simulation_run.status,
            "trials": simulation_run.trials,
            "seed": simulation_run.seed,
            "correlated": simulation_run.correlated,
            "started_at": simulation_run.started_at.isoformat() if simulation_run.started_at else None,
            "completed_at": simulation_run.completed_at.isoformat() if simulation_run.completed_at else None,
            "exposure": {
                "baseline_eal_mean": simulation_run.baseline_eal_mean,
                "baseline_eal_median": simulation_run.baseline_eal_median,
                "baseline_p95": simulation_run.baseline_p95,
                "baseline_p99": simulation_run.baseline_p99,
                "residual_eal_mean": simulation_run.eal_mean,
                "residual_eal_median": simulation_run.eal_median,
                "residual_p95": simulation_run.p95,
                "residual_p99": simulation_run.p99,
            },
            "risk_reduction": {
                "realised_reduction_eal_mean": simulation_run.realised_reduction_eal_mean,
                "realised_reduction_p95": simulation_run.realised_reduction_p95,
                "realised_reduction_p99": simulation_run.realised_reduction_p99,
            },
        }

        if simulation_run.scenario_results:
            sorted_scenarios = sorted(simulation_run.scenario_results, key=lambda s: s.risk_model_code)
            for s in sorted_scenarios:
                scenarios_data.append({
                    "risk_model_code": s.risk_model_code,
                    "risk_model_name": s.risk_model_name,
                    "baseline_mean": s.baseline_mean,
                    "baseline_median": s.baseline_median,
                    "baseline_p95": s.baseline_p95,
                    "baseline_p99": s.baseline_p99,
                    "residual_mean": s.mean,
                    "residual_median": s.median,
                    "residual_p95": s.p95,
                    "residual_p99": s.p99,
                    "realised_reduction_mean": s.realised_reduction_mean,
                    "contribution_pct": s.contribution_pct,
                })

    # 4. Knowledge Base & Cryptographic Provenance (QUAN-71 / ADR-022)
    kb = db.get(KnowledgeBaseVersion, assessment.knowledge_base_version_id)
    kb_version_code = kb.label if kb else None

    provenance_data = {
        "knowledge_base_version_id": str(assessment.knowledge_base_version_id),
        "kb_version": kb_version_code,
        "engine_version": simulation_run.engine_version if simulation_run else None,
        "git_commit_sha": simulation_run.git_commit_sha if simulation_run else None,
        "contract_version": simulation_run.contract_version if simulation_run else None,
        "input_state_fingerprint": simulation_run.input_state_fingerprint if simulation_run else None,
    }

    # 5. Programme Value & Budget Headroom
    prog_value_data = None
    if simulation_run:
        try:
            pv = compute_programme_value(db, assessment)
        except Exception as exc:
            logger.exception("Failed to compute authoritative programme value for assessment %s", assessment.id)
            raise ExportAssemblyError("Authoritative programme value computation failed.") from exc

        budget_headroom_val = None
        if assessment.annual_cyber_budget is not None:
            try:
                budget_headroom_val = calculate_remaining_budget_headroom(
                    annual_cyber_budget=assessment.annual_cyber_budget,
                    committed_actual_spend=pv.investment_summary.annualised_actual_investment,
                )
            except Exception as exc:
                logger.exception("Failed to calculate budget headroom for assessment %s", assessment.id)
                raise ExportAssemblyError("Authoritative budget headroom calculation failed.") from exc

        prog_value_data = {
            "reporting_currency": pv.reporting_currency,
            "exposure": {
                "baseline_eal": pv.baseline_exposure.eal_mean if pv.baseline_exposure else None,
                "residual_eal": pv.residual_exposure.eal_mean if pv.residual_exposure else None,
            },
            "risk_reduction": {
                "estimated_financial_risk_reduction": pv.risk_reduction.estimated_financial_risk_reduction if pv.risk_reduction else None,
                "delta_p95": pv.risk_reduction.delta_p95 if pv.risk_reduction else None,
                "delta_p99": pv.risk_reduction.delta_p99 if pv.risk_reduction else None,
            },
            "investments": {
                "actual_investments_count": pv.investment_summary.actual_investments_count,
                "reference_investments_count": pv.investment_summary.reference_investments_count,
                "annualised_actual_spend": float(pv.investment_summary.annualised_actual_investment),
                "annualised_actual_opex": float(pv.investment_summary.annualised_actual_opex),
                "annualised_actual_capex": float(pv.investment_summary.annualised_actual_capex),
                "non_matching_annualised_actual_spend": {
                    k: float(v) for k, v in pv.investment_summary.non_matching_annualised_actual_spend.items()
                },
                "annualised_reference_cost_by_currency": {
                    k: float(v) for k, v in pv.investment_summary.annualised_reference_cost_by_currency.items()
                },
            },
            "programme_value": {
                "modelled_net_programme_value": float(pv.programme_value.modelled_net_programme_value) if pv.programme_value.modelled_net_programme_value is not None else None,
                "cost_effectiveness": float(pv.programme_value.cost_effectiveness) if pv.programme_value.cost_effectiveness is not None else None,
                "cost_effectiveness_ratio": float(pv.programme_value.cost_effectiveness_ratio) if pv.programme_value.cost_effectiveness_ratio is not None else None,
                "qualifier": pv.programme_value.qualifier,
            },
            "budget_headroom": {
                "annual_cyber_budget": float(assessment.annual_cyber_budget) if assessment.annual_cyber_budget is not None else None,
                "remaining_budget_headroom": float(budget_headroom_val) if budget_headroom_val is not None else None,
            },
        }

    # 6. Recorded Security Investments
    raw_investments = list_investments(db, assessment)
    investments_data = [
        {
            "id": str(inv.id),
            "name": inv.name,
            "category": inv.category,
            "cost_type": inv.cost_type,
            "amount": float(inv.amount),
            "currency": inv.currency,
            "period_start": inv.period_start.isoformat() if inv.period_start else None,
            "period_end": inv.period_end.isoformat() if inv.period_end else None,
            "amortisation_years": inv.amortisation_years,
            "control_code": inv.control_code,
            "is_reference_cost": inv.is_reference_cost,
            "notes": inv.notes,
            "created_at": inv.created_at.isoformat() if inv.created_at else None,
        }
        for inv in raw_investments
    ]

    # 7. Control Domain Contribution
    control_contribution_data = None
    if simulation_run:
        try:
            cc = compute_control_contribution(db, assessment)
        except Exception as exc:
            logger.exception("Failed to compute authoritative control contribution for assessment %s", assessment.id)
            raise ExportAssemblyError("Authoritative control contribution computation failed.") from exc

        control_contribution_data = {
            "reporting_currency": cc.reporting_currency,
            "programme_delta_eal": cc.programme_delta_eal,
            "sum_eligible_marginal_contributions": cc.sum_eligible_marginal_contributions,
            "sum_raw_marginal_contributions": cc.sum_raw_marginal_contributions,
            "unallocated_programme_interaction_effect": cc.unallocated_programme_interaction_effect,
            "unallocated_programme_interaction_share": cc.unallocated_programme_interaction_share,
            "attribution_status": cc.attribution_status,
            "attribution_reason": cc.attribution_reason,
            "domains": [d.model_dump() for d in cc.domains],
            "controls": [c.model_dump() for c in cc.controls],
        }

    return {
        "export_version": "1.0",
        "exported_at": now_iso,
        "assessment": assessment_data,
        "simulation": simulation_data,
        "programme_value": prog_value_data,
        "scenarios": scenarios_data,
        "investments": investments_data,
        "control_contribution": control_contribution_data,
        "provenance": provenance_data,
    }


def build_executive_export_csv(assessment: Assessment, db: Session) -> str:
    """
    Produces a single RFC 4180-compliant Scenario & Financial Risk Summary CSV table.
    Deterministic header columns and deterministic row ordering.
    """
    try:
        simulation_run = get_latest_simulation_run(db, assessment)
    except NoSimulationRunExistsError:
        simulation_run = None

    headers = [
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

    output = io.StringIO()
    writer = csv.writer(output, lineterminator="\r\n")
    writer.writerow(headers)

    if simulation_run and simulation_run.scenario_results:
        # Deterministic ordering by risk_model_code
        sorted_scenarios = sorted(simulation_run.scenario_results, key=lambda s: s.risk_model_code)
        for s in sorted_scenarios:
            writer.writerow([
                s.risk_model_code,
                s.risk_model_name,
                s.baseline_mean if s.baseline_mean is not None else "",
                s.baseline_p95 if s.baseline_p95 is not None else "",
                s.baseline_p99 if s.baseline_p99 is not None else "",
                s.mean if s.mean is not None else "",
                s.p95 if s.p95 is not None else "",
                s.p99 if s.p99 is not None else "",
                s.realised_reduction_mean if s.realised_reduction_mean is not None else "",
                s.contribution_pct if s.contribution_pct is not None else "",
            ])
        # Summary row for Total Portfolio
        writer.writerow([
            "TOTAL",
            "Total Portfolio",
            simulation_run.baseline_eal_mean if simulation_run.baseline_eal_mean is not None else "",
            simulation_run.baseline_p95 if simulation_run.baseline_p95 is not None else "",
            simulation_run.baseline_p99 if simulation_run.baseline_p99 is not None else "",
            simulation_run.eal_mean if simulation_run.eal_mean is not None else "",
            simulation_run.p95 if simulation_run.p95 is not None else "",
            simulation_run.p99 if simulation_run.p99 is not None else "",
            simulation_run.realised_reduction_eal_mean if simulation_run.realised_reduction_eal_mean is not None else "",
            100.0,
        ])

    return output.getvalue()
