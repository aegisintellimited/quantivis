"""
Control Contribution domain service (QUAN-56 / ADR-019).

Dynamic read-time synthesis of Leave-One-Out (LOO) marginal control attribution
evaluating the relative importance of individual controls and control domains
within the context of an active, calibrated cybersecurity programme:

    Y = EAL_full (authoritative residual EAL from latest SimulationRun)
    Y_without_i = EAL from counterfactual simulation with ONLY control i removed (not_implemented)
    M_raw,i = Y_without_i - Y (Raw Marginal Risk Impact, unmanipulated simulation delta)
    M_eligible,i = max(0.0, M_raw,i) (Eligible Marginal Contribution allocation basis)
    S_i = M_eligible,i / SUM(M_eligible) (Relative Contribution Share)
    I_prog = ΔEAL - SUM(M_eligible) (Unallocated Programme Interaction Effect)
    S_I = I_prog / ΔEAL (Unallocated Programme Interaction Share)

Mathematical Allocation Identity:
    ΔEAL == SUM(M_eligible) + I_prog (within floating-point tolerance)

Strict Epistemic & Domain Boundaries:
1. Dynamic read-time calculation -- zero persisted derived metrics, zero migrations (head=0011).
2. Gross of insurance / before insurance recovery (ADR-010).
3. No false causality / no causal control-level decomposition / no synthetic currency attribution (ADR-019).
4. Raw marginals are preserved in full precision and never clamped in storage.
5. In-memory LRU caching (@functools.lru_cache(maxsize=128)) keyed by str(simulation_run.id).
6. Non-additive remainder is termed 'Unallocated Programme Interaction Effect', representing an unallocated accounting residual.
7. No claims of statistical significance or variance thresholds on negative marginals.
"""
from __future__ import annotations

import functools
import logging
import uuid
from typing import Literal

import numpy as np
from sqlalchemy.orm import Session

from app.assessment_models import Assessment, AssessmentRiskModelSelection
from app.calibration_engine import (
    _applicable_control_codes,
    _load_fair_mapping_rule_lookup,
    _resolve_control_maturity,
)
from app.knowledge_models import Control, FairMappingRule, KnowledgeBaseVersion, RiskModel
from app.schemas import (
    AssessmentControlContributionOut,
    ControlContributionDomainOut,
    ControlContributionItemOut,
)
from app.simulation_adapter import load_simulation_inputs
from app.simulation_reader import NoSimulationRunExistsError, get_latest_simulation_run
from quantivis_core.simulation import run_simulation
from quantivis_core.types import CascadeRule, Scenario

logger = logging.getLogger(__name__)

# Simulation execution constants matching SimulationRun defaults & ADR-019 specification
N_TRIALS = 10_000
SEED = 42
CORRELATED = True
FALLBACK_CATEGORY = "General Security Controls"
REPORTING_CURRENCY_DEFAULT = "NGN"
LRU_CACHE_MAXSIZE = 128


# =========================================================================
# Pure Mathematical & Allocation Helpers (Testable Without Database)
# =========================================================================

def calculate_raw_marginal(eal_without_control: float, eal_full: float) -> float:
    """
    Raw Marginal Risk Impact:
        M_raw,i = EAL_without_control_i - EAL_full
    Preserves exact numerical precision, including zero or negative deltas.
    """
    return float(eal_without_control - eal_full)


def calculate_eligible_marginal(raw_marginal: float) -> float:
    """
    Eligible Marginal Contribution:
        M_eligible,i = max(0.0, M_raw,i)
    Derived allocation basis for relative contribution share computation.
    """
    return float(max(0.0, raw_marginal))


def determine_marginal_status(
    raw_marginal: float | None, is_implemented: bool
) -> Literal["positive", "zero", "negative", "unimplemented"]:
    """
    Determines marginal status strictly per ADR-019.
    No statistical significance or noise claims are made.
    """
    if not is_implemented:
        return "unimplemented"
    if raw_marginal is None or raw_marginal == 0.0:
        return "zero"
    elif raw_marginal > 0.0:
        return "positive"
    else:
        return "negative"


def calculate_relative_shares(
    eligible_marginals: dict[str, float],
) -> tuple[dict[str, float] | None, float]:
    """
    Calculates Relative Contribution Shares:
        S_i = M_eligible,i / SUM(M_eligible)
    Returns (shares_dict, sum_eligible). If sum_eligible <= 0.0, returns (None, 0.0).
    When available, SUM(S_i) == 1.0 (100.0%).
    """
    sum_eligible = float(sum(eligible_marginals.values()))
    if sum_eligible <= 0.0:
        return None, 0.0
    shares = {code: float(val / sum_eligible) for code, val in eligible_marginals.items()}
    return shares, sum_eligible


def calculate_programme_interaction(
    delta_eal: float, sum_eligible: float
) -> tuple[float | None, float | None]:
    """
    Calculates Unallocated Programme Interaction Effect:
        I_prog = ΔEAL - SUM(M_eligible)
        S_I = I_prog / ΔEAL
    Mathematical allocation identity:
        ΔEAL == SUM(M_eligible) + I_prog
    If delta_eal <= 0.0, returns (None, None).
    """
    if delta_eal <= 0.0:
        return None, None
    i_prog = float(delta_eal - sum_eligible)
    s_prog = float(i_prog / delta_eal)
    return i_prog, s_prog


def aggregate_domains(
    controls: list[ControlContributionItemOut],
    sum_eligible: float,
    is_attribution_available: bool,
) -> list[ControlContributionDomainOut]:
    """
    Aggregates control contributions into functional security domains (Control.category).
    Domain relative contribution share is:
        S_D = SUM_{i in D} S_i = M_eligible,D / SUM(M_eligible)
    """
    domains_map: dict[str, dict] = {}
    for item in controls:
        cat = item.category or FALLBACK_CATEGORY
        if cat not in domains_map:
            domains_map[cat] = {
                "raw_sum": 0.0,
                "eligible_sum": 0.0,
                "share_sum": 0.0,
                "count": 0,
            }
        d = domains_map[cat]
        d["count"] += 1
        if item.raw_marginal_contribution is not None:
            d["raw_sum"] += item.raw_marginal_contribution
        if item.eligible_marginal_contribution is not None:
            d["eligible_sum"] += item.eligible_marginal_contribution
        if item.relative_contribution_share is not None:
            d["share_sum"] += item.relative_contribution_share

    result: list[ControlContributionDomainOut] = []
    for name, d in domains_map.items():
        share = d["share_sum"] if (is_attribution_available and sum_eligible > 0.0) else None
        raw = d["raw_sum"] if is_attribution_available else None
        eligible = d["eligible_sum"] if is_attribution_available else None
        result.append(
            ControlContributionDomainOut(
                name=name,
                raw_marginal_contribution=raw,
                eligible_marginal_contribution=eligible,
                relative_contribution_share=share,
                controls_count=d["count"],
            )
        )

    # Sort domains by relative contribution share descending, then eligible contribution, then name
    result.sort(
        key=lambda dom: (
            dom.relative_contribution_share if dom.relative_contribution_share is not None else -1.0,
            dom.eligible_marginal_contribution if dom.eligible_marginal_contribution is not None else -1.0,
            dom.name,
        ),
        reverse=True,
    )
    return result


def _build_unallocated_control_items(
    all_controls: list[Control],
    control_maturity: dict[str, tuple[str, str]],
    target_param_by_control: dict[str, str],
) -> list[ControlContributionItemOut]:
    """
    Helper for edge cases where programme attribution is not applicable (ΔEAL <= 0 or zero active controls).
    Builds the control items list with null shares.
    """
    items: list[ControlContributionItemOut] = []
    for c in all_controls:
        mat, _ = control_maturity.get(c.code, ("not_implemented", "defaulted_unanswered"))
        is_active = mat != "not_implemented"
        target_param = target_param_by_control.get(c.code, "unknown")
        category = c.category or FALLBACK_CATEGORY
        items.append(
            ControlContributionItemOut(
                control_code=c.code,
                control_name=c.name,
                category=category,
                maturity_level=mat,
                target_parameter=target_param,
                raw_marginal_contribution=0.0 if not is_active else None,
                eligible_marginal_contribution=0.0 if not is_active else None,
                relative_contribution_share=None,
                marginal_status="unimplemented" if not is_active else "zero",
            )
        )
    items.sort(key=lambda i: (0 if i.marginal_status != "unimplemented" else 1, i.control_name))
    return items


# =========================================================================
# Counterfactual Scenario Construction
# =========================================================================

def build_counterfactual_scenarios_for_control(
    risk_models: list[RiskModel],
    app_codes_by_rm: dict[uuid.UUID, set[str]],
    control_maturity: dict[str, tuple[str, str]],
    rule_lookup: dict[tuple[str, str], FairMappingRule],
    omitted_control_code: str,
) -> list[Scenario]:
    """
    Constructs the counterfactual Scenario list with omitted_control_code set to 'not_implemented'
    (adjustment factor = 1.0), preserving all other control maturities, baseline parameters,
    and the sequence_number contract (QUAN-5).
    """
    counterfactual_maturity = dict(control_maturity)
    counterfactual_maturity[omitted_control_code] = ("not_implemented", "explicit")

    scenarios: list[Scenario] = []
    for rm in risk_models:
        applicable = app_codes_by_rm[rm.id]
        fractions: dict[str, float] = {}
        for c_code in applicable:
            mat, _ = counterfactual_maturity[c_code]
            rule = rule_lookup.get((c_code, mat))
            if rule is not None:
                fractions[rule.target_parameter] = (
                    fractions.get(rule.target_parameter, 1.0) * float(rule.adjustment_value)
                )

        tef_fraction = fractions.get("tef", 1.0)
        vulnerability_fraction = fractions.get("vulnerability", 1.0)
        primary_loss_fraction = fractions.get("primary_loss_ml", 1.0)

        scenarios.append(
            Scenario(
                code=rm.code,
                name=rm.name,
                sequence_number=rm.sequence_number,
                tef_min=float(rm.baseline_tef_min) * tef_fraction,
                tef_ml=float(rm.baseline_tef_ml) * tef_fraction,
                tef_max=float(rm.baseline_tef_max) * tef_fraction,
                vulnerability=float(rm.baseline_vulnerability) * vulnerability_fraction,
                primary_loss_min=float(rm.baseline_primary_loss_min) * primary_loss_fraction,
                primary_loss_ml=float(rm.baseline_primary_loss_ml) * primary_loss_fraction,
                primary_loss_max=float(rm.baseline_primary_loss_max) * primary_loss_fraction,
                fx_share=float(rm.baseline_fx_share),
                secondary_probability=float(rm.baseline_secondary_probability),
                secondary_loss_min=float(rm.baseline_secondary_loss_min),
                secondary_loss_ml=float(rm.baseline_secondary_loss_ml),
                secondary_loss_max=float(rm.baseline_secondary_loss_max),
            )
        )
    return scenarios


# =========================================================================
# In-Memory LRU Cache & Simulation Execution
# =========================================================================

@functools.lru_cache(maxsize=LRU_CACHE_MAXSIZE)
def _cached_execute_loo_simulations(
    simulation_run_id_str: str,
    full_eal: float,
    fx_params: tuple[float, float, float, float],
    correlation_matrix_tuple: tuple[tuple[float, ...], ...],
    cascade_rules_tuple: tuple[CascadeRule, ...],
    counterfactuals_tuple: tuple[tuple[str, tuple[Scenario, ...]], ...],
) -> dict[str, float]:
    """
    Executes the Monte Carlo simulations for each counterfactual in the Leave-One-Out set.
    Cached via @functools.lru_cache(maxsize=128) keyed strictly by simulation_run_id_str
    and hashable representations of the inputs.

    Returns:
        dict mapping control_code -> raw_marginal (EAL_without_i - full_eal)
    """
    fx_min, fx_ml, fx_max, base_fx = fx_params
    corr_matrix = np.array(correlation_matrix_tuple, dtype=float)
    cascade_rules = list(cascade_rules_tuple)

    raw_marginals: dict[str, float] = {}
    for control_code, scenarios_tuple in counterfactuals_tuple:
        scenarios = list(scenarios_tuple)
        sim_res = run_simulation(
            scenarios=scenarios,
            fx_min=fx_min,
            fx_ml=fx_ml,
            fx_max=fx_max,
            base_fx=base_fx,
            n_trials=N_TRIALS,
            seed=SEED,
            correlation_matrix=corr_matrix,
            cascade_rules=cascade_rules,
        )
        eal_without = float(np.mean(sim_res.total_loss))
        raw_marginal = calculate_raw_marginal(eal_without, full_eal)
        raw_marginals[control_code] = raw_marginal

    return raw_marginals


def clear_control_contribution_cache() -> None:
    """Clears the in-memory LRU cache. Useful for test isolation."""
    _cached_execute_loo_simulations.cache_clear()


def get_control_contribution_cache_info():
    """Returns the cache statistics (hits, misses, maxsize, currsize)."""
    return _cached_execute_loo_simulations.cache_info()


# =========================================================================
# Main Orchestration Function (Dynamic Read-Time)
# =========================================================================

def compute_control_contribution(
    db: Session,
    assessment: Assessment,
    reporting_currency: str = REPORTING_CURRENCY_DEFAULT,
) -> AssessmentControlContributionOut:
    """
    Dynamically orchestrates the Leave-One-Out (LOO) marginal control attribution
    for an assessment, evaluating relative importance against the authoritative
    immutable simulation run.
    """
    # 1. Read latest completed simulation run (QUAN-53)
    try:
        sim_run = get_latest_simulation_run(db, assessment)
    except NoSimulationRunExistsError:
        return AssessmentControlContributionOut(
            assessment_id=assessment.id,
            has_simulation=False,
            simulation_run_id=None,
            reporting_currency=reporting_currency,
            attribution_status="no_simulation",
            attribution_reason="No completed simulation run exists for this assessment.",
            programme_delta_eal=None,
            sum_eligible_marginal_contributions=None,
            sum_raw_marginal_contributions=None,
            unallocated_programme_interaction_effect=None,
            unallocated_programme_interaction_share=None,
            domains=[],
            controls=[],
        )

    # 2. Check baseline exposure metrics (pre-QUAN-53 safeguard)
    if sim_run.baseline_eal_mean is None or sim_run.eal_mean is None:
        return AssessmentControlContributionOut(
            assessment_id=assessment.id,
            has_simulation=True,
            simulation_run_id=sim_run.id,
            reporting_currency=reporting_currency,
            attribution_status="no_simulation",
            attribution_reason="Baseline exposure is not populated for this simulation run. Re-run simulation to generate paired baseline metrics.",
            programme_delta_eal=None,
            sum_eligible_marginal_contributions=None,
            sum_raw_marginal_contributions=None,
            unallocated_programme_interaction_effect=None,
            unallocated_programme_interaction_share=None,
            domains=[],
            controls=[],
        )

    # 3. Load KnowledgeBaseVersion and controls
    kb = db.get(KnowledgeBaseVersion, assessment.knowledge_base_version_id)
    if kb is None:
        raise ValueError(f"KnowledgeBaseVersion {assessment.knowledge_base_version_id} does not exist.")

    all_controls = (
        db.query(Control)
        .filter(Control.knowledge_base_version_id == assessment.knowledge_base_version_id)
        .all()
    )

    control_maturity = _resolve_control_maturity(db, assessment)
    rule_lookup = _load_fair_mapping_rule_lookup(db, assessment)

    target_param_by_control: dict[str, str] = {}
    for (c_code, _), r in rule_lookup.items():
        if c_code not in target_param_by_control:
            target_param_by_control[c_code] = r.target_parameter

    # 4. Exposure & ΔEAL
    baseline_eal = float(sim_run.baseline_eal_mean)
    residual_eal = float(sim_run.eal_mean)
    delta_eal = float(baseline_eal - residual_eal)

    # Case G: Zero Programme Risk Reduction
    if delta_eal == 0.0:
        items = _build_unallocated_control_items(all_controls, control_maturity, target_param_by_control)
        domains = aggregate_domains(items, sum_eligible=0.0, is_attribution_available=False)
        return AssessmentControlContributionOut(
            assessment_id=assessment.id,
            has_simulation=True,
            simulation_run_id=sim_run.id,
            reporting_currency=reporting_currency,
            attribution_status="zero_programme_reduction",
            attribution_reason="Modelled programme risk reduction (ΔEAL) is zero. Relative contribution attribution is not applicable.",
            programme_delta_eal=0.0,
            sum_eligible_marginal_contributions=0.0,
            sum_raw_marginal_contributions=0.0,
            unallocated_programme_interaction_effect=None,
            unallocated_programme_interaction_share=None,
            domains=domains,
            controls=items,
        )

    # Case H: Negative Programme Risk Reduction (Residual exceeds baseline)
    if delta_eal < 0.0:
        items = _build_unallocated_control_items(all_controls, control_maturity, target_param_by_control)
        domains = aggregate_domains(items, sum_eligible=0.0, is_attribution_available=False)
        return AssessmentControlContributionOut(
            assessment_id=assessment.id,
            has_simulation=True,
            simulation_run_id=sim_run.id,
            reporting_currency=reporting_currency,
            attribution_status="negative_programme_reduction",
            attribution_reason="Modelled programme risk reduction (ΔEAL) is negative (residual EAL exceeds baseline EAL). Relative contribution attribution is disabled to prevent manufactured attribution.",
            programme_delta_eal=delta_eal,
            sum_eligible_marginal_contributions=None,
            sum_raw_marginal_contributions=None,
            unallocated_programme_interaction_effect=None,
            unallocated_programme_interaction_share=None,
            domains=domains,
            controls=items,
        )

    # 5. Partition Active vs Unimplemented Controls
    active_controls = [
        c for c in all_controls
        if control_maturity.get(c.code, ("not_implemented", ""))[0] != "not_implemented"
    ]

    # Case A: Zero Active Controls
    if len(active_controls) == 0:
        items = _build_unallocated_control_items(all_controls, control_maturity, target_param_by_control)
        domains = aggregate_domains(items, sum_eligible=0.0, is_attribution_available=False)
        return AssessmentControlContributionOut(
            assessment_id=assessment.id,
            has_simulation=True,
            simulation_run_id=sim_run.id,
            reporting_currency=reporting_currency,
            attribution_status="no_active_controls",
            attribution_reason="No active controls implemented in assessment.",
            programme_delta_eal=delta_eal,
            sum_eligible_marginal_contributions=0.0,
            sum_raw_marginal_contributions=0.0,
            unallocated_programme_interaction_effect=None,
            unallocated_programme_interaction_share=None,
            domains=domains,
            controls=items,
        )

    # 6. Load Structural Simulation Inputs
    inputs = load_simulation_inputs(db, assessment.id)
    risk_models = (
        db.query(RiskModel)
        .join(AssessmentRiskModelSelection, AssessmentRiskModelSelection.risk_model_id == RiskModel.id)
        .filter(AssessmentRiskModelSelection.assessment_id == assessment.id)
        .order_by(RiskModel.sequence_number)
        .all()
    )
    app_codes_by_rm = {rm.id: _applicable_control_codes(db, rm.id) for rm in risk_models}

    # 7. Build Counterfactual Scenarios per Active Control
    counterfactuals_list: list[tuple[str, tuple[Scenario, ...]]] = []
    for c in active_controls:
        scenarios = build_counterfactual_scenarios_for_control(
            risk_models=risk_models,
            app_codes_by_rm=app_codes_by_rm,
            control_maturity=control_maturity,
            rule_lookup=rule_lookup,
            omitted_control_code=c.code,
        )
        counterfactuals_list.append((c.code, tuple(scenarios)))

    # 8. Execute LOO Simulations via LRU Cache
    fx_params = (float(kb.fx_min), float(kb.fx_ml), float(kb.fx_max), float(kb.base_fx))
    corr_matrix_tuple = tuple(tuple(float(val) for val in row) for row in inputs["correlation_matrix"])
    cascade_rules_tuple = tuple(inputs["cascade_rules"])
    counterfactuals_tuple = tuple(counterfactuals_list)

    raw_marginals = _cached_execute_loo_simulations(
        simulation_run_id_str=str(sim_run.id),
        full_eal=residual_eal,
        fx_params=fx_params,
        correlation_matrix_tuple=corr_matrix_tuple,
        cascade_rules_tuple=cascade_rules_tuple,
        counterfactuals_tuple=counterfactuals_tuple,
    )

    # 9. Calculate Eligible Marginals, Shares, Residuals
    eligible_marginals = {code: calculate_eligible_marginal(m) for code, m in raw_marginals.items()}
    sum_raw = float(sum(raw_marginals.values()))
    shares, sum_eligible = calculate_relative_shares(eligible_marginals)

    # Case C / E: Non-positive sum of eligible marginals
    if sum_eligible <= 0.0:
        i_prog = delta_eal
        s_prog = 1.0
        attribution_status = "no_positive_marginals"
        attribution_reason = (
            "No individual control demonstrated positive marginal removal impact. "
            "Modelled risk reduction is entirely unallocated."
        )
    else:
        i_prog, s_prog = calculate_programme_interaction(delta_eal, sum_eligible)
        attribution_status = "available"
        attribution_reason = None

    # 10. Assemble Control Items
    control_items: list[ControlContributionItemOut] = []
    for c in all_controls:
        mat, _ = control_maturity.get(c.code, ("not_implemented", "defaulted_unanswered"))
        is_active = mat != "not_implemented"
        target_param = target_param_by_control.get(c.code, "unknown")
        category = c.category or FALLBACK_CATEGORY

        if is_active:
            m_raw = raw_marginals[c.code]
            m_elig = eligible_marginals[c.code]
            share = shares.get(c.code, 0.0) if shares is not None else None
            status = determine_marginal_status(m_raw, is_implemented=True)
        else:
            m_raw = 0.0
            m_elig = 0.0
            share = 0.0 if shares is not None else None
            status = "unimplemented"

        control_items.append(
            ControlContributionItemOut(
                control_code=c.code,
                control_name=c.name,
                category=category,
                maturity_level=mat,
                target_parameter=target_param,
                raw_marginal_contribution=m_raw,
                eligible_marginal_contribution=m_elig,
                relative_contribution_share=share,
                marginal_status=status,
            )
        )

    # Presentation ordering: active controls first (by share / eligible impact descending), then unimplemented by name
    control_items.sort(
        key=lambda item: (
            0 if item.marginal_status != "unimplemented" else 1,
            -(item.relative_contribution_share if item.relative_contribution_share is not None else -1.0),
            -(item.eligible_marginal_contribution if item.eligible_marginal_contribution is not None else -1.0),
            item.control_name,
        )
    )

    # 11. Aggregate Domains
    domains = aggregate_domains(
        controls=control_items,
        sum_eligible=sum_eligible,
        is_attribution_available=(attribution_status == "available"),
    )

    return AssessmentControlContributionOut(
        assessment_id=assessment.id,
        has_simulation=True,
        simulation_run_id=sim_run.id,
        reporting_currency=reporting_currency,
        attribution_status=attribution_status,
        attribution_reason=attribution_reason,
        programme_delta_eal=delta_eal,
        sum_eligible_marginal_contributions=sum_eligible,
        sum_raw_marginal_contributions=sum_raw,
        unallocated_programme_interaction_effect=i_prog,
        unallocated_programme_interaction_share=s_prog,
        domains=domains,
        controls=control_items,
    )
