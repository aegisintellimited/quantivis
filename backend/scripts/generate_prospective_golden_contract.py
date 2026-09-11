"""
QUAN-66: One-Time Generator Script for Prospective Golden Regression Contract.

Executes the production prospective investment analysis path on the canonical
Gateway Bank Plc demo tenant in `aeg8_test` to generate authoritative expected
outputs for:
- Case A: Single-control decision ready (pam: intermediate -> advanced)
- Case B: Multi-control portfolio (pam: advanced + waf: intermediate)
- Case C: Diagnostic / incomplete cost (pam: advanced without costs)

Governing Boundaries:
- Runs strictly on `aeg8_test`.
- Uses seed=42, trials=10,000, correlated=True.
- Captures authoritative outputs and serializes into prospective_golden_v1.json.
- Recorded outputs are FROZEN into git and never modified dynamically during tests.
"""
from __future__ import annotations

import datetime
import json
import os
import pathlib
import urllib.parse
from decimal import Decimal
from typing import Any

# 1. Force DATABASE_URL to target aeg8_test specifically
current_url = os.environ.get(
    "DATABASE_URL",
    "postgresql+psycopg://aeg8:aeg8_dev_password@db:5432/aeg8",
)
parsed = urllib.parse.urlparse(current_url)
test_db_url = urllib.parse.urlunparse(parsed._replace(path="/aeg8_test"))
os.environ["DATABASE_URL"] = test_db_url

from sqlalchemy import create_engine, text
from sqlalchemy.orm import Session

from app.config import settings
settings.database_url = test_db_url

import app.database
app.database.engine.dispose()
app.database.engine = create_engine(test_db_url, pool_pre_ping=True)

from app.assessment_models import Assessment
from app.investment_analysis import evaluate_investment_analysis
from app.models import Organisation, OrganisationMembership, User
from app.prospective_cost import (
    ProspectiveCostSource,
    ProspectiveEvaluationMode,
)
from app.schemas import InvestmentAnalysisIn, ProposedControlInvestmentIn
from scripts.seed_demo_tenant import (
    ORGANISATION_NAME,
    reset_demo_tenant,
    seed_golden_demo_tenant,
)

FIXTURE_PATH = (
    pathlib.Path(__file__).resolve().parent.parent
    / "tests"
    / "fixtures"
    / "golden_scenario"
    / "prospective_golden_v1.json"
)


def to_float(val: Any) -> float | None:
    if val is None:
        return None
    return float(val)


def main() -> None:
    with Session(app.database.engine) as session:
        print("=== Generating QUAN-66 Prospective Golden Contract ===")
        print(f"Connected to database: {parsed.path.lstrip('/')}")

        # Ensure demo tenant is seeded in aeg8_test
        print("Resetting and seeding Gateway Bank Plc demo tenant...")
        reset_demo_tenant(session, confirm=True)
        seed_result = seed_golden_demo_tenant(session)
        session.commit()
        print(f"Seed status: {seed_result.get('status')}")

        org = session.query(Organisation).filter(Organisation.name == ORGANISATION_NAME).first()
        assert org is not None, "Gateway Bank Plc organisation not found"

        assessment = session.query(Assessment).filter(Assessment.organisation_id == org.id).first()
        assert assessment is not None, "Assessment not found"
        assert assessment.status == "approved", f"Assessment must be approved, got {assessment.status}"

        ciso_user = (
            session.query(User)
            .join(OrganisationMembership, OrganisationMembership.user_id == User.id)
            .filter(
                OrganisationMembership.organisation_id == org.id,
                User.email == "ciso@gatewaybank.demo",
            )
            .first()
        )
        assert ciso_user is not None, "CISO user not found"

        # ----------------------------------------------------------------------
        # CASE A: Single-Control Decision Ready
        # pam: intermediate -> advanced, CAPEX 5M (1y), OPEX 2M
        # ----------------------------------------------------------------------
        print("\nExecuting Case A (Single-control decision ready)...")
        case_a_input = {
            "proposed_controls": [
                {
                    "control_code": "pam",
                    "proposed_maturity_level": "advanced",
                    "include_capex": True,
                    "capex_amount": 5_000_000.0,
                    "amortisation_years": 1,
                    "capex_source_type": ProspectiveCostSource.CUSTOMER_OVERRIDE.value,
                    "include_opex": True,
                    "opex_amount": 2_000_000.0,
                    "opex_source_type": ProspectiveCostSource.CUSTOMER_OVERRIDE.value,
                    "currency": "NGN",
                }
            ],
            "mode": ProspectiveEvaluationMode.DECISION_STRICT.value,
            "trials": 10000,
            "seed": 42,
            "correlated": True,
            "reporting_currency": "NGN",
        }

        payload_a = InvestmentAnalysisIn(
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
            trials=10000,
            seed=42,
            correlated=True,
            reporting_currency="NGN",
        )

        res_a = evaluate_investment_analysis(session, assessment, payload_a)
        print(f"Case A evaluated: Delta EAL = {res_a.delta_eal:,.2f}, Net Benefit = {float(res_a.modelled_net_benefit):,.2f}")

        case_a_outputs = {
            "current_residual": {
                "eal_mean": to_float(res_a.risk_evaluation.current_residual.eal_mean),
                "eal_median": to_float(res_a.risk_evaluation.current_residual.eal_median),
                "p95": to_float(res_a.risk_evaluation.current_residual.p95),
                "p99": to_float(res_a.risk_evaluation.current_residual.p99),
            },
            "prospective_future": {
                "eal_mean": to_float(res_a.risk_evaluation.prospective_future.eal_mean),
                "eal_median": to_float(res_a.risk_evaluation.prospective_future.eal_median),
                "p95": to_float(res_a.risk_evaluation.prospective_future.p95),
                "p99": to_float(res_a.risk_evaluation.prospective_future.p99),
            },
            "delta_eal": to_float(res_a.delta_eal),
            "delta_p95": to_float(res_a.delta_p95),
            "delta_p99": to_float(res_a.delta_p99),
            "prospective_annualised_capex": to_float(res_a.cost_evaluation.total_annualised_capex),
            "prospective_annualised_opex": to_float(res_a.cost_evaluation.total_annualised_opex),
            "prospective_annualised_cost": to_float(res_a.prospective_annualised_cost),
            "modelled_net_benefit": to_float(res_a.modelled_net_benefit),
            "cost_effectiveness": to_float(res_a.cost_effectiveness),
            "breakeven_expenditure": to_float(res_a.breakeven_expenditure),
            "annual_cyber_budget": to_float(res_a.budget_headroom.annual_cyber_budget),
            "committed_actual_annualised_spend": to_float(res_a.budget_headroom.committed_actual_annualised_spend),
            "remaining_budget_headroom": to_float(res_a.remaining_budget_headroom),
            "prospective_budget_surplus_deficit": to_float(res_a.prospective_budget_surplus_deficit),
            "decision_ready": res_a.decision_ready,
            "scenarios": [
                {
                    "scenario_code": s.scenario_code,
                    "scenario_name": s.scenario_name,
                    "current_mean": to_float(s.current_mean),
                    "prospective_mean": to_float(s.prospective_mean),
                    "delta_mean": to_float(s.delta_mean),
                }
                for s in res_a.risk_evaluation.scenarios
            ],
        }

        # ----------------------------------------------------------------------
        # CASE B: Multi-Control Portfolio
        # pam: advanced + waf: intermediate, complete costs
        # ----------------------------------------------------------------------
        print("\nExecuting Case B (Multi-control portfolio)...")
        case_b_input = {
            "proposed_controls": [
                {
                    "control_code": "pam",
                    "proposed_maturity_level": "advanced",
                    "include_capex": True,
                    "capex_amount": 5_000_000.0,
                    "amortisation_years": 1,
                    "capex_source_type": ProspectiveCostSource.CUSTOMER_OVERRIDE.value,
                    "include_opex": True,
                    "opex_amount": 2_000_000.0,
                    "opex_source_type": ProspectiveCostSource.CUSTOMER_OVERRIDE.value,
                    "currency": "NGN",
                },
                {
                    "control_code": "waf",
                    "proposed_maturity_level": "intermediate",
                    "include_capex": True,
                    "capex_amount": 3_000_000.0,
                    "amortisation_years": 1,
                    "capex_source_type": ProspectiveCostSource.CUSTOMER_OVERRIDE.value,
                    "include_opex": True,
                    "opex_amount": 1_500_000.0,
                    "opex_source_type": ProspectiveCostSource.CUSTOMER_OVERRIDE.value,
                    "currency": "NGN",
                },
            ],
            "mode": ProspectiveEvaluationMode.DECISION_STRICT.value,
            "trials": 10000,
            "seed": 42,
            "correlated": True,
            "reporting_currency": "NGN",
        }

        payload_b = InvestmentAnalysisIn(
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
                    currency="NGN",
                ),
            ],
            mode=ProspectiveEvaluationMode.DECISION_STRICT,
            trials=10000,
            seed=42,
            correlated=True,
            reporting_currency="NGN",
        )

        res_b = evaluate_investment_analysis(session, assessment, payload_b)
        print(f"Case B evaluated: Delta EAL = {res_b.delta_eal:,.2f}, Net Benefit = {float(res_b.modelled_net_benefit):,.2f}")

        case_b_outputs = {
            "current_residual": {
                "eal_mean": to_float(res_b.risk_evaluation.current_residual.eal_mean),
                "eal_median": to_float(res_b.risk_evaluation.current_residual.eal_median),
                "p95": to_float(res_b.risk_evaluation.current_residual.p95),
                "p99": to_float(res_b.risk_evaluation.current_residual.p99),
            },
            "prospective_future": {
                "eal_mean": to_float(res_b.risk_evaluation.prospective_future.eal_mean),
                "eal_median": to_float(res_b.risk_evaluation.prospective_future.eal_median),
                "p95": to_float(res_b.risk_evaluation.prospective_future.p95),
                "p99": to_float(res_b.risk_evaluation.prospective_future.p99),
            },
            "delta_eal": to_float(res_b.delta_eal),
            "delta_p95": to_float(res_b.delta_p95),
            "delta_p99": to_float(res_b.delta_p99),
            "prospective_annualised_capex": to_float(res_b.cost_evaluation.total_annualised_capex),
            "prospective_annualised_opex": to_float(res_b.cost_evaluation.total_annualised_opex),
            "prospective_annualised_cost": to_float(res_b.prospective_annualised_cost),
            "modelled_net_benefit": to_float(res_b.modelled_net_benefit),
            "cost_effectiveness": to_float(res_b.cost_effectiveness),
            "breakeven_expenditure": to_float(res_b.breakeven_expenditure),
            "annual_cyber_budget": to_float(res_b.budget_headroom.annual_cyber_budget),
            "committed_actual_annualised_spend": to_float(res_b.budget_headroom.committed_actual_annualised_spend),
            "remaining_budget_headroom": to_float(res_b.remaining_budget_headroom),
            "prospective_budget_surplus_deficit": to_float(res_b.prospective_budget_surplus_deficit),
            "decision_ready": res_b.decision_ready,
            "scenarios": [
                {
                    "scenario_code": s.scenario_code,
                    "scenario_name": s.scenario_name,
                    "current_mean": to_float(s.current_mean),
                    "prospective_mean": to_float(s.prospective_mean),
                    "delta_mean": to_float(s.delta_mean),
                }
                for s in res_b.risk_evaluation.scenarios
            ],
        }

        # ----------------------------------------------------------------------
        # CASE C: Diagnostic / Incomplete Cost
        # pam: advanced without costs in DIAGNOSTIC mode
        # ----------------------------------------------------------------------
        print("\nExecuting Case C (Diagnostic / incomplete cost)...")
        case_c_input = {
            "proposed_controls": [
                {
                    "control_code": "pam",
                    "proposed_maturity_level": "advanced",
                }
            ],
            "mode": ProspectiveEvaluationMode.DIAGNOSTIC.value,
            "trials": 10000,
            "seed": 42,
            "correlated": True,
            "reporting_currency": "NGN",
        }

        payload_c = InvestmentAnalysisIn(
            proposed_controls=[
                ProposedControlInvestmentIn(
                    control_code="pam",
                    proposed_maturity_level="advanced",
                )
            ],
            mode=ProspectiveEvaluationMode.DIAGNOSTIC,
            trials=10000,
            seed=42,
            correlated=True,
            reporting_currency="NGN",
        )

        res_c = evaluate_investment_analysis(session, assessment, payload_c)
        print(f"Case C evaluated: Delta EAL = {res_c.delta_eal:,.2f}, Decision Ready = {res_c.decision_ready}")

        case_c_outputs = {
            "current_residual": {
                "eal_mean": to_float(res_c.risk_evaluation.current_residual.eal_mean),
                "eal_median": to_float(res_c.risk_evaluation.current_residual.eal_median),
                "p95": to_float(res_c.risk_evaluation.current_residual.p95),
                "p99": to_float(res_c.risk_evaluation.current_residual.p99),
            },
            "prospective_future": {
                "eal_mean": to_float(res_c.risk_evaluation.prospective_future.eal_mean),
                "eal_median": to_float(res_c.risk_evaluation.prospective_future.eal_median),
                "p95": to_float(res_c.risk_evaluation.prospective_future.p95),
                "p99": to_float(res_c.risk_evaluation.prospective_future.p99),
            },
            "delta_eal": to_float(res_c.delta_eal),
            "delta_p95": to_float(res_c.delta_p95),
            "delta_p99": to_float(res_c.delta_p99),
            "prospective_annualised_capex": to_float(res_c.cost_evaluation.total_annualised_capex),
            "prospective_annualised_opex": to_float(res_c.cost_evaluation.total_annualised_opex),
            "prospective_annualised_cost": to_float(res_c.prospective_annualised_cost),
            "modelled_net_benefit": to_float(res_c.modelled_net_benefit),
            "cost_effectiveness": to_float(res_c.cost_effectiveness),
            "breakeven_expenditure": to_float(res_c.breakeven_expenditure),
            "annual_cyber_budget": to_float(res_c.budget_headroom.annual_cyber_budget),
            "committed_actual_annualised_spend": to_float(res_c.budget_headroom.committed_actual_annualised_spend),
            "remaining_budget_headroom": to_float(res_c.remaining_budget_headroom),
            "prospective_budget_surplus_deficit": to_float(res_c.prospective_budget_surplus_deficit),
            "decision_ready": res_c.decision_ready,
            "missing_cost_controls_count": len(res_c.missing_cost_controls),
        }

        # ----------------------------------------------------------------------
        # Assemble Complete Fixture
        # ----------------------------------------------------------------------
        fixture_data = {
            "contract": {
                "schema_version": "1.0",
                "contract_version": "1.0",
                "knowledge_base_version": "v1.0",
                "simulation_parameters": {
                    "trials": 10000,
                    "seed": 42,
                    "correlated": True,
                },
                "tenant_profile": {
                    "organisation_name": ORGANISATION_NAME,
                    "reporting_currency": "NGN",
                },
                "canonical_cases": {
                    "case_a_single_control": {
                        "description": "Single-control screening: pam intermediate -> advanced with complete candidate costs (CAPEX 5M amortised 1y, OPEX 2M)",
                        "input": case_a_input,
                        "expected_outputs": case_a_outputs,
                    },
                    "case_b_portfolio": {
                        "description": "Multi-control portfolio: pam (advanced) + waf (intermediate) evaluated as ONE unified prospective state",
                        "input": case_b_input,
                        "expected_outputs": case_b_outputs,
                    },
                    "case_c_diagnostic": {
                        "description": "Risk-only proposal: pam (advanced) without candidate costs in DIAGNOSTIC mode",
                        "input": case_c_input,
                        "expected_outputs": case_c_outputs,
                    },
                },
            },
            "provenance": {
                "generated_at": datetime.datetime.now(datetime.timezone.utc).isoformat(),
                "generating_git_commit": "b8a3c8426ff840712b16aee1e791f83f567c7d6a",
                "generator_module": "backend.scripts.generate_prospective_golden_contract",
                "validation_context": "QUAN-66 Prospective Golden Regression Contract",
            },
        }

        FIXTURE_PATH.parent.mkdir(parents=True, exist_ok=True)
        with open(FIXTURE_PATH, "w", encoding="utf-8") as f:
            json.dump(fixture_data, f, indent=2)

        print(f"\nSuccessfully wrote prospective golden fixture to:\n  {FIXTURE_PATH}")


if __name__ == "__main__":
    main()
