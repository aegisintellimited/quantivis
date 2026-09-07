"""
QUAN-57B: Golden Scenario Regression Contract & Numerical Invariants.

Formal, authoritative regression contract for Quantivis:
- Layer 1: Fixture Validation (schema, versioning, contract keys, parameter constraints)
- Layer 2: Full End-to-End Pipeline Execution (executes against aeg8_test with savepoint rollback)
- Layer 3: Authoritative Numerical Assertions (rel=1e-5 for Monte Carlo floats, exact for discrete/math)
- Layer 4: Mathematical Identities & Invariants (asserted independently of expected numbers)
- Layer 5: Reproducibility Protocol (bit-for-bit determinism under identical fixed-path configuration)

Governing Boundaries:
- Production code generates results; Golden fixture judges results.
- Production code NEVER reads expected_outputs.
- Preserves QUAN-53 Common Random Numbers (CRN) boundary (no micro-level stream-equivalence across LOO branches).
- All tests execute strictly against aeg8_test via ADR-017 transaction/savepoint isolation.
"""
from __future__ import annotations

import json
import pathlib
import uuid

import pytest
from sqlalchemy import event
from sqlalchemy.orm import Session

from app.assessment_models import Assessment
from app.control_contribution import compute_control_contribution
from app.database import engine
from app.knowledge_models import KnowledgeBaseVersion, RiskModel
from app.models import Organisation, OrganisationMembership, Role, User
from app.programme_value import compute_programme_value
from app.simulation_models import SimulationRun, SimulationScenarioResult
from scripts.seed_demo_tenant import (
    ORGANISATION_NAME,
    load_golden_scenario_spec,
    reset_demo_tenant,
    seed_golden_demo_tenant,
)

FIXTURE_PATH = (
    pathlib.Path(__file__).resolve().parent
    / "fixtures"
    / "golden_scenario"
    / "golden_scenario_v1.json"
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
def golden_fixture_data():
    """Loads the raw golden_scenario_v1.json data containing contract and provenance."""
    with open(FIXTURE_PATH, "r", encoding="utf-8") as f:
        return json.load(f)


# ==============================================================================
# LAYER 1: FIXTURE VALIDATION
# ==============================================================================

def test_layer1_fixture_schema_and_contract_structure(golden_fixture_data):
    """
    Layer 1: Validates that golden_scenario_v1.json conforms strictly to the
    Golden Contract schema and isolates contract from provenance.
    """
    assert "contract" in golden_fixture_data, "Fixture missing 'contract' block"
    assert "provenance" in golden_fixture_data, "Fixture missing 'provenance' block"

    contract = golden_fixture_data["contract"]
    provenance = golden_fixture_data["provenance"]

    # Structural / Discrete invariants
    assert contract["contract_version"] == "1.0"
    assert contract["schema_version"] == "1.0"
    assert contract["knowledge_base_version"] == "v1.0"

    sim_params = contract["simulation_parameters"]
    assert sim_params["trials"] == 10000
    assert sim_params["seed"] == 42
    assert sim_params["correlated"] is True

    # Entities coverage
    assert len(contract["demo_users"]) == 3
    assert len(contract["control_responses"]) == 10
    assert len(contract["security_investments"]) == 9
    assert contract["tenant_profile"]["organisation_name"] == ORGANISATION_NAME

    # Expected outputs presence and top-level keys
    assert "expected_outputs" in contract
    expected = contract["expected_outputs"]
    assert "simulation" in expected
    assert "scenario_results" in expected
    assert "programme_value" in expected
    assert "control_contribution" in expected

    assert len(expected["scenario_results"]) == 8
    assert len(expected["control_contribution"]["domains"]) == 7
    assert len(expected["control_contribution"]["controls"]) == 10

    # Provenance metadata completeness
    assert "generated_at" in provenance
    assert "generating_git_commit" in provenance
    assert "generator_module" in provenance


# ==============================================================================
# LAYER 2: FULL END-TO-END PIPELINE EXECUTION
# ==============================================================================

def test_layer2_pipeline_execution_and_persistence(db):
    """
    Layer 2: Executes the production pipeline against aeg8_test without mocking.
    Verifies that all entities are created and linked correctly.
    """
    reset_demo_tenant(db, confirm=True)
    seed_result = seed_golden_demo_tenant(db, warm_cache=False)
    assert seed_result["status"] == "seeded"

    org = db.query(Organisation).filter(Organisation.name == ORGANISATION_NAME).first()
    assert org is not None

    assessment = db.query(Assessment).filter(Assessment.organisation_id == org.id).first()
    assert assessment is not None
    assert assessment.status == "approved"

    sim_run = (
        db.query(SimulationRun)
        .filter(SimulationRun.assessment_id == assessment.id)
        .order_by(SimulationRun.started_at.desc())
        .first()
    )
    assert sim_run is not None
    assert sim_run.status == "completed"
    assert sim_run.trials == 10000
    assert sim_run.seed == 42
    assert sim_run.correlated is True

    scenario_count = (
        db.query(SimulationScenarioResult)
        .filter(SimulationScenarioResult.simulation_run_id == sim_run.id)
        .count()
    )
    assert scenario_count == 8


# ==============================================================================
# LAYER 3: AUTHORITATIVE NUMERICAL ASSERTIONS
# ==============================================================================

def test_layer3_authoritative_numerical_contract(db, golden_fixture_data):
    """
    Layer 3: Asserts that production-generated outputs match the authoritative
    expected outputs in contract.expected_outputs using the approved tolerance policy:
      - Monte Carlo floating-point outputs: rel=1e-5
      - Discrete / Exact investment math: exact
      - Discrete / Categorical statuses: exact
    """
    reset_demo_tenant(db, confirm=True)
    seed_result = seed_golden_demo_tenant(db, warm_cache=False)
    org_id = uuid.UUID(seed_result["organisation_id"])

    assessment = db.query(Assessment).filter(Assessment.organisation_id == org_id).first()
    sim_run = (
        db.query(SimulationRun)
        .filter(SimulationRun.assessment_id == assessment.id)
        .order_by(SimulationRun.started_at.desc())
        .first()
    )

    pv = compute_programme_value(db, assessment)
    cc = compute_control_contribution(db, assessment)

    expected = golden_fixture_data["contract"]["expected_outputs"]
    exp_sim = expected["simulation"]
    exp_pv = expected["programme_value"]
    exp_cc = expected["control_contribution"]

    # 1. Simulation Distributional Metrics (rel=1e-5, converted to float for clean comparison)
    assert float(sim_run.baseline_eal_mean) == pytest.approx(exp_sim["baseline_eal_mean"], rel=1e-5)
    assert float(sim_run.baseline_eal_median) == pytest.approx(exp_sim["baseline_eal_median"], rel=1e-5)
    assert float(sim_run.baseline_p95) == pytest.approx(exp_sim["baseline_p95"], rel=1e-5)
    assert float(sim_run.baseline_p99) == pytest.approx(exp_sim["baseline_p99"], rel=1e-5)

    assert float(sim_run.eal_mean) == pytest.approx(exp_sim["residual_eal_mean"], rel=1e-5)
    assert float(sim_run.eal_median) == pytest.approx(exp_sim["residual_eal_median"], rel=1e-5)
    assert float(sim_run.p95) == pytest.approx(exp_sim["residual_p95"], rel=1e-5)
    assert float(sim_run.p99) == pytest.approx(exp_sim["residual_p99"], rel=1e-5)

    assert float(pv.risk_reduction.estimated_financial_risk_reduction) == pytest.approx(exp_sim["delta_eal"], rel=1e-5)
    assert float(pv.risk_reduction.delta_p95) == pytest.approx(exp_sim["delta_p95"], rel=1e-5)
    assert float(pv.risk_reduction.delta_p99) == pytest.approx(exp_sim["delta_p99"], rel=1e-5)

    # 2. Per-Scenario Means (rel=1e-5)
    scenario_results = (
        db.query(SimulationScenarioResult, RiskModel.code)
        .join(RiskModel, SimulationScenarioResult.risk_model_id == RiskModel.id)
        .filter(SimulationScenarioResult.simulation_run_id == sim_run.id)
        .all()
    )
    actual_scen_map = {code: sr for sr, code in scenario_results}
    for exp_scen in expected["scenario_results"]:
        code = exp_scen["scenario_code"]
        assert code in actual_scen_map, f"Scenario {code} missing in actual run"
        actual_sr = actual_scen_map[code]
        assert float(actual_sr.baseline_mean) == pytest.approx(exp_scen["baseline_mean"], rel=1e-5)
        assert float(actual_sr.mean) == pytest.approx(exp_scen["residual_mean"], rel=1e-5)
        if exp_scen["residual_median"] == 0.0:
            assert float(actual_sr.median) == 0.0
        else:
            assert float(actual_sr.median) == pytest.approx(exp_scen["residual_median"], rel=1e-5)
        if exp_scen["residual_p95"] == 0.0:
            assert float(actual_sr.p95) == 0.0
        else:
            assert float(actual_sr.p95) == pytest.approx(exp_scen["residual_p95"], rel=1e-5)
        if exp_scen["residual_p99"] == 0.0:
            assert float(actual_sr.p99) == 0.0
        else:
            assert float(actual_sr.p99) == pytest.approx(exp_scen["residual_p99"], rel=1e-5)
        assert float(actual_sr.contribution_pct) == pytest.approx(exp_scen["contribution_pct"], rel=1e-5)

    # 3. Programme Value Metrics (Exact for investment run-rates; rel=1e-5 for net value & cost effectiveness)
    assert float(pv.investment_summary.annualised_actual_opex) == pytest.approx(exp_pv["annualised_actual_opex"], rel=1e-6)
    assert float(pv.investment_summary.annualised_actual_capex) == pytest.approx(exp_pv["annualised_actual_capex"], rel=1e-6)
    assert float(pv.investment_summary.annualised_actual_investment) == pytest.approx(exp_pv["annualised_actual_investment"], rel=1e-6)
    assert float(pv.programme_value.modelled_net_programme_value) == pytest.approx(exp_pv["modelled_net_programme_value"], rel=1e-5)
    assert float(pv.programme_value.cost_effectiveness) == pytest.approx(exp_pv["cost_effectiveness"], rel=1e-5)

    # 4. Control Contribution Aggregate Metrics (rel=1e-5)
    assert cc.attribution_status == exp_cc["attribution_status"]
    assert cc.reporting_currency == exp_cc["reporting_currency"]
    assert float(cc.programme_delta_eal) == pytest.approx(exp_cc["programme_delta_eal"], rel=1e-5)
    assert float(cc.sum_raw_marginal_contributions) == pytest.approx(exp_cc["sum_raw_marginal_contributions"], rel=1e-5)
    assert float(cc.sum_eligible_marginal_contributions) == pytest.approx(exp_cc["sum_eligible_marginal_contributions"], rel=1e-5)
    assert float(cc.unallocated_programme_interaction_effect) == pytest.approx(exp_cc["unallocated_programme_interaction_effect"], rel=1e-5)
    assert float(cc.unallocated_programme_interaction_share) == pytest.approx(exp_cc["unallocated_programme_interaction_share"], rel=1e-5)

    # 5. Domains Breakdown (rel=1e-5 for non-zero shares; exact for zero)
    actual_dom_map = {d.name: d for d in cc.domains}
    for exp_dom in exp_cc["domains"]:
        name = exp_dom["name"]
        assert name in actual_dom_map, f"Domain {name} missing in actual run"
        actual_dom = actual_dom_map[name]
        assert actual_dom.controls_count == exp_dom["controls_count"]
        if exp_dom["eligible_marginal_contribution"] == 0.0:
            assert float(actual_dom.eligible_marginal_contribution) == 0.0
            assert float(actual_dom.relative_contribution_share) == 0.0
        else:
            assert float(actual_dom.eligible_marginal_contribution) == pytest.approx(exp_dom["eligible_marginal_contribution"], rel=1e-5)
            assert float(actual_dom.relative_contribution_share) == pytest.approx(exp_dom["relative_contribution_share"], rel=1e-5)

    # 6. Control Drill-down Items
    actual_ctrl_map = {c.control_code: c for c in cc.controls}
    for exp_ctrl in exp_cc["controls"]:
        code = exp_ctrl["control_code"]
        assert code in actual_ctrl_map, f"Control {code} missing in actual run"
        actual_ctrl = actual_ctrl_map[code]
        assert actual_ctrl.marginal_status == exp_ctrl["marginal_status"]
        assert actual_ctrl.maturity_level == exp_ctrl["maturity_level"]
        assert actual_ctrl.category == exp_ctrl["category"]

        if exp_ctrl["eligible_marginal_contribution"] == 0.0:
            assert float(actual_ctrl.eligible_marginal_contribution) == 0.0
            assert float(actual_ctrl.relative_contribution_share) == 0.0
        else:
            assert float(actual_ctrl.raw_marginal_contribution) == pytest.approx(exp_ctrl["raw_marginal_contribution"], rel=1e-5)
            assert float(actual_ctrl.eligible_marginal_contribution) == pytest.approx(exp_ctrl["eligible_marginal_contribution"], rel=1e-5)
            assert float(actual_ctrl.relative_contribution_share) == pytest.approx(exp_ctrl["relative_contribution_share"], rel=1e-5)


# ==============================================================================
# LAYER 4: MATHEMATICAL IDENTITIES & STRUCTURAL INVARIANTS
# ==============================================================================

def test_layer4_mathematical_identities_and_invariants(db):
    """
    Layer 4: Validates that fundamental mathematical, financial, and attribution
    identities hold true independently of the specific expected numbers.
    """
    reset_demo_tenant(db, confirm=True)
    seed_result = seed_golden_demo_tenant(db, warm_cache=False)
    org_id = uuid.UUID(seed_result["organisation_id"])

    assessment = db.query(Assessment).filter(Assessment.organisation_id == org_id).first()
    sim_run = (
        db.query(SimulationRun)
        .filter(SimulationRun.assessment_id == assessment.id)
        .order_by(SimulationRun.started_at.desc())
        .first()
    )

    pv = compute_programme_value(db, assessment)
    cc = compute_control_contribution(db, assessment)

    base_eal = float(sim_run.baseline_eal_mean)
    res_eal = float(sim_run.eal_mean)
    base_med = float(sim_run.baseline_eal_median)
    res_med = float(sim_run.eal_median)
    base_p95 = float(sim_run.baseline_p95)
    res_p95 = float(sim_run.p95)
    base_p99 = float(sim_run.baseline_p99)
    res_p99 = float(sim_run.p99)

    # Invariant 1: Directional Exposure & Tail Ordering
    assert 0 < res_eal < base_eal
    assert res_med <= res_p95 <= res_p99
    assert base_med <= base_p95 <= base_p99

    # Invariant 2: Risk Reduction Arithmetic Identities
    delta_eal = base_eal - res_eal
    assert float(pv.risk_reduction.estimated_financial_risk_reduction) == pytest.approx(delta_eal, rel=1e-6)

    delta_p95 = base_p95 - res_p95
    assert float(pv.risk_reduction.delta_p95) == pytest.approx(delta_p95, rel=1e-6)

    delta_p99 = base_p99 - res_p99
    assert float(pv.risk_reduction.delta_p99) == pytest.approx(delta_p99, rel=1e-6)

    # Invariant 3: Investment Scoping & Arithmetic
    annualised_opex = float(pv.investment_summary.annualised_actual_opex)
    annualised_capex = float(pv.investment_summary.annualised_actual_capex)
    total_investment = float(pv.investment_summary.annualised_actual_investment)
    assert total_investment == pytest.approx(annualised_opex + annualised_capex, rel=1e-6)

    # Reference cost excluded from actual investment
    assert pv.investment_summary.reference_investments_count == 1
    assert "NGN" in pv.investment_summary.annualised_reference_cost_by_currency
    ref_ngn = float(pv.investment_summary.annualised_reference_cost_by_currency["NGN"])
    assert ref_ngn == pytest.approx(50_000_000 * 365.25 / 365, rel=1e-6)
    # Confirm reference cost is NOT added into annualised_actual_investment
    assert total_investment < annualised_opex + annualised_capex + ref_ngn

    # Foreign spend isolated
    assert "USD" in pv.investment_summary.non_matching_annualised_actual_spend
    usd_spend = float(pv.investment_summary.non_matching_annualised_actual_spend["USD"])
    assert usd_spend == pytest.approx(50_000 * 365.25 / 365, rel=1e-6)

    # Invariant 4: Modelled Net Programme Value & Cost Effectiveness Identities
    expected_net = delta_eal - total_investment
    assert float(pv.programme_value.modelled_net_programme_value) == pytest.approx(expected_net, rel=1e-6)

    expected_cost_eff = delta_eal / total_investment
    assert float(pv.programme_value.cost_effectiveness) == pytest.approx(expected_cost_eff, rel=1e-6)

    # Invariant 5: Control Contribution Mathematical Allocation Identity (ADR-019)
    # ΔEAL ≡ Σ M_eligible + I_prog
    sum_eligible = float(cc.sum_eligible_marginal_contributions)
    i_prog = float(cc.unallocated_programme_interaction_effect)
    assert delta_eal == pytest.approx(sum_eligible + i_prog, rel=1e-6)

    # Invariant 6: Sub-Additivity on Golden Model
    # Σ M_eligible < ΔEAL, implying positive interaction residual
    assert sum_eligible < delta_eal
    assert i_prog > 0.0
    assert float(cc.unallocated_programme_interaction_share) == pytest.approx(i_prog / delta_eal, rel=1e-6)

    # Invariant 7: Relative Share Normalisation
    # Active control shares sum to 100% (within machine rounding 1e-6)
    active_shares = [float(c.relative_contribution_share) for c in cc.controls if c.relative_contribution_share is not None]
    assert sum(active_shares) == pytest.approx(1.0, abs=1e-6)

    domain_shares = [float(d.relative_contribution_share) for d in cc.domains if d.relative_contribution_share is not None]
    assert sum(domain_shares) == pytest.approx(1.0, abs=1e-6)

    # Invariant 8: Negative Marginal Handling (offline_immutable_backups)
    backups_ctrl = next((c for c in cc.controls if c.control_code == "offline_immutable_backups"), None)
    assert backups_ctrl is not None
    assert float(backups_ctrl.raw_marginal_contribution) < 0.0
    assert float(backups_ctrl.eligible_marginal_contribution) == 0.0
    assert float(backups_ctrl.relative_contribution_share) == 0.0
    assert backups_ctrl.marginal_status == "negative"

    # Invariant 9: Unimplemented Control Handling (mdr)
    mdr_ctrl = next((c for c in cc.controls if c.control_code == "mdr"), None)
    assert mdr_ctrl is not None
    assert float(mdr_ctrl.raw_marginal_contribution) == 0.0
    assert float(mdr_ctrl.eligible_marginal_contribution) == 0.0
    assert float(mdr_ctrl.relative_contribution_share) == 0.0
    assert mdr_ctrl.marginal_status == "unimplemented"


# ==============================================================================
# LAYER 5: REPRODUCIBILITY PROTOCOL
# ==============================================================================

def test_layer5_deterministic_reproducibility(db):
    """
    Layer 5: Reproducibility protocol.
    Runs the full pipeline twice under identical inputs and configuration.
    Proves that the fixed execution path produces bit-for-bit identical floats.
    Does NOT assert micro-level stream equivalence across LOO counterfactual branches.
    """
    # First execution
    reset_demo_tenant(db, confirm=True)
    res1 = seed_golden_demo_tenant(db, warm_cache=False)
    org1_id = uuid.UUID(res1["organisation_id"])
    asmt1 = db.query(Assessment).filter(Assessment.organisation_id == org1_id).first()
    sim1 = (
        db.query(SimulationRun)
        .filter(SimulationRun.assessment_id == asmt1.id)
        .order_by(SimulationRun.started_at.desc())
        .first()
    )
    pv1 = compute_programme_value(db, asmt1)
    cc1 = compute_control_contribution(db, asmt1)

    # Snapshot scalars from run 1 before reset
    run1_metrics = {
        "baseline_eal_mean": float(sim1.baseline_eal_mean),
        "baseline_eal_median": float(sim1.baseline_eal_median),
        "baseline_p95": float(sim1.baseline_p95),
        "baseline_p99": float(sim1.baseline_p99),
        "eal_mean": float(sim1.eal_mean),
        "eal_median": float(sim1.eal_median),
        "p95": float(sim1.p95),
        "p99": float(sim1.p99),
        "delta_eal": float(pv1.risk_reduction.estimated_financial_risk_reduction),
        "net_value": float(pv1.programme_value.modelled_net_programme_value),
        "cost_eff": float(pv1.programme_value.cost_effectiveness),
        "sum_eligible": float(cc1.sum_eligible_marginal_contributions),
        "interaction_effect": float(cc1.unallocated_programme_interaction_effect),
        "control_raws": {c.control_code: float(c.raw_marginal_contribution) for c in cc1.controls if c.raw_marginal_contribution is not None},
    }

    # Second execution (after clean reset)
    reset_demo_tenant(db, confirm=True)
    res2 = seed_golden_demo_tenant(db, warm_cache=False)
    org2_id = uuid.UUID(res2["organisation_id"])
    asmt2 = db.query(Assessment).filter(Assessment.organisation_id == org2_id).first()
    sim2 = (
        db.query(SimulationRun)
        .filter(SimulationRun.assessment_id == asmt2.id)
        .order_by(SimulationRun.started_at.desc())
        .first()
    )
    pv2 = compute_programme_value(db, asmt2)
    cc2 = compute_control_contribution(db, asmt2)

    run2_metrics = {
        "baseline_eal_mean": float(sim2.baseline_eal_mean),
        "baseline_eal_median": float(sim2.baseline_eal_median),
        "baseline_p95": float(sim2.baseline_p95),
        "baseline_p99": float(sim2.baseline_p99),
        "eal_mean": float(sim2.eal_mean),
        "eal_median": float(sim2.eal_median),
        "p95": float(sim2.p95),
        "p99": float(sim2.p99),
        "delta_eal": float(pv2.risk_reduction.estimated_financial_risk_reduction),
        "net_value": float(pv2.programme_value.modelled_net_programme_value),
        "cost_eff": float(pv2.programme_value.cost_effectiveness),
        "sum_eligible": float(cc2.sum_eligible_marginal_contributions),
        "interaction_effect": float(cc2.unallocated_programme_interaction_effect),
        "control_raws": {c.control_code: float(c.raw_marginal_contribution) for c in cc2.controls if c.raw_marginal_contribution is not None},
    }

    # Bit-for-bit exact equality across consecutive runs on identical environment
    assert run1_metrics["baseline_eal_mean"] == run2_metrics["baseline_eal_mean"]
    assert run1_metrics["baseline_eal_median"] == run2_metrics["baseline_eal_median"]
    assert run1_metrics["baseline_p95"] == run2_metrics["baseline_p95"]
    assert run1_metrics["baseline_p99"] == run2_metrics["baseline_p99"]

    assert run1_metrics["eal_mean"] == run2_metrics["eal_mean"]
    assert run1_metrics["eal_median"] == run2_metrics["eal_median"]
    assert run1_metrics["p95"] == run2_metrics["p95"]
    assert run1_metrics["p99"] == run2_metrics["p99"]

    assert run1_metrics["delta_eal"] == run2_metrics["delta_eal"]
    assert run1_metrics["net_value"] == run2_metrics["net_value"]
    assert run1_metrics["cost_eff"] == run2_metrics["cost_eff"]

    assert run1_metrics["sum_eligible"] == run2_metrics["sum_eligible"]
    assert run1_metrics["interaction_effect"] == run2_metrics["interaction_effect"]

    # Control deltas bit-for-bit
    for code, val1 in run1_metrics["control_raws"].items():
        assert val1 == run2_metrics["control_raws"][code], f"Bit-level mismatch for control {code}"
