"""
QUAN-62: Prospective Risk Orchestration Core

Pure prospective risk and security state orchestration service for Quantivis Future Investment Analysis.
Answers the foundational counterfactual question:
"If one or more controls move to proposed maturity levels, what is the resulting financial
risk distribution, and how much risk is reduced compared with the current approved residual state?"

Architectural Guarantees:
- Zero double calibration: Future states are reconstructed from Reference Model v1 baselines
  plus the complete proposed maturity map, applying FairMappingRule multipliers exactly once.
- Single simulation engine: Delegates numerical execution strictly to quantivis_core.simulation.run_simulation.
- Deterministic paired execution (ADR-020): seed=42, trials=10,000, correlated=True.
- Portfolio non-additivity: Single unified prospective state and single simulation per portfolio proposal.
- Transient analysis: Zero database mutations or migrations; Alembic head remains 0011.
- Pure domain service: Decoupled from HTTP, JWT, User, Role, and organisation membership.
"""
from __future__ import annotations

from collections import OrderedDict
import logging
import uuid
from typing import Any

import numpy as np
from sqlalchemy.orm import Session

from app.assessment_models import Assessment, CalibratedScenario
from app.calibration_engine import (
    _applicable_control_codes,
    _load_fair_mapping_rule_lookup,
    _resolve_control_maturity,
)
from app.knowledge_models import FairMappingRule, KnowledgeBaseVersion, RiskModel
from app.schemas import (
    ProposedControlMaturity,
    ProspectiveDistributionMetrics,
    ProspectiveRiskEvaluationResult,
    ProspectiveScenarioDelta,
)
from app.simulation_adapter import load_simulation_inputs
from app.simulation_models import SimulationRun, SimulationScenarioResult
from quantivis_core.simulation import run_simulation
from quantivis_core.types import Scenario

logger = logging.getLogger(__name__)

# --- Constants & Configuration ---

VALID_MATURITY_LEVELS: set[str] = {
    "not_implemented",
    "basic",
    "intermediate",
    "advanced",
}

DEFAULT_TRIALS: int = 10_000
DEFAULT_SEED: int = 42
DEFAULT_CORRELATED: bool = True
REPORTING_CURRENCY_DEFAULT: str = "NGN"
_CACHE_MAX_SIZE: int = 128


# --- Domain Exceptions ---

class ProspectiveRiskError(Exception):
    """Base exception for all prospective risk orchestration errors."""


class AssessmentNotFoundError(ProspectiveRiskError):
    """Raised when the specified assessment is not found."""


class TenantAccessDeniedError(ProspectiveRiskError):
    """Raised when access to an assessment belonging to another organisation is denied."""


class AssessmentNotApprovedError(ProspectiveRiskError):
    """Raised when prospective risk analysis is attempted against an unapproved assessment."""


class AssessmentNotCalibratedError(ProspectiveRiskError):
    """Raised when prospective risk analysis is attempted on an assessment without calibrated scenarios."""


class KnowledgeBaseVersionNotFoundError(ProspectiveRiskError):
    """Raised when the assessment's pinned KnowledgeBaseVersion does not exist."""


class KnowledgeBaseVersionMismatchError(ProspectiveRiskError):
    """Raised when risk models do not match the assessment's pinned KnowledgeBaseVersion."""


class UnknownControlCodeError(ProspectiveRiskError):
    """Raised when a proposed control code is not recognized in the pinned Knowledge Base."""


class InvalidMaturityLevelError(ProspectiveRiskError):
    """Raised when a proposed maturity level is not a recognized maturity level."""


class DuplicateControlProposalError(ProspectiveRiskError):
    """Raised when a control code appears more than once in the proposed control list."""


# --- In-Memory LRU Cache ---

_PROSPECTIVE_CACHE: OrderedDict[tuple, ProspectiveRiskEvaluationResult] = OrderedDict()


def clear_prospective_cache() -> None:
    """Clear the in-memory prospective simulation cache (primarily for tests)."""
    _PROSPECTIVE_CACHE.clear()


def get_prospective_cache_size() -> int:
    """Return the current number of cached evaluation results."""
    return len(_PROSPECTIVE_CACHE)


# --- Pure Validation & State-Construction Functions (Slice 62.1) ---

def validate_proposed_controls(
    proposed_controls: list[ProposedControlMaturity],
    valid_control_codes: set[str],
) -> None:
    """
    Validates proposed control modifications:
    - No duplicate control codes in proposal
    - Control codes must exist in the pinned Knowledge Base version
    - Proposed maturity levels must be one of: not_implemented, basic, intermediate, advanced
    """
    seen_codes: set[str] = set()
    for prop in proposed_controls:
        if prop.control_code in seen_codes:
            raise DuplicateControlProposalError(
                f"Duplicate control code {prop.control_code!r} in proposed controls."
            )
        seen_codes.add(prop.control_code)

        if prop.control_code not in valid_control_codes:
            raise UnknownControlCodeError(
                f"Control code {prop.control_code!r} is not recognized in the pinned Knowledge Base."
            )

        if prop.proposed_maturity_level not in VALID_MATURITY_LEVELS:
            raise InvalidMaturityLevelError(
                f"Invalid maturity level {prop.proposed_maturity_level!r} for control {prop.control_code!r}. "
                f"Must be one of: {sorted(VALID_MATURITY_LEVELS)}."
            )


def build_complete_proposed_maturity_map(
    current_maturity_map: dict[str, str],
    proposed_controls: list[ProposedControlMaturity],
) -> dict[str, str]:
    """
    Overlays proposed control adjustments onto the complete resolved current maturity map.
    Preserves all unchanged controls at their current resolved maturity level.
    Returns a complete mapping of control_code -> maturity_level for ALL controls in the KB.
    """
    proposed_map = dict(current_maturity_map)
    for prop in proposed_controls:
        proposed_map[prop.control_code] = prop.proposed_maturity_level
    return proposed_map


def calculate_prospective_fractions(
    applicable_codes: list[str] | set[str],
    proposed_maturity_map: dict[str, str],
    rule_lookup: dict[tuple[str, str], FairMappingRule],
) -> dict[str, float]:
    """
    Calculates multiplicative attenuation fractions per FAIR parameter from RMv1 baseline.
    Rules are applied exactly once per applicable control.
    """
    fractions: dict[str, float] = {}
    for c_code in applicable_codes:
        mat_level = proposed_maturity_map.get(c_code, "not_implemented")
        rule = rule_lookup.get((c_code, mat_level))
        if rule is not None:
            param = rule.target_parameter
            fractions[param] = fractions.get(param, 1.0) * float(rule.adjustment_value)
    return fractions


def build_prospective_scenarios(
    risk_models: list[RiskModel],
    app_codes_by_rm: dict[uuid.UUID, set[str] | list[str]],
    proposed_maturity_map: dict[str, str],
    rule_lookup: dict[tuple[str, str], FairMappingRule],
) -> list[Scenario]:
    """
    Constructs the complete prospective Scenario list from RMv1 baselines + proposed maturity map.
    Preserves strict sequence_number ordering contract (QUAN-5).
    Applies FairMappingRule multipliers exactly once per parameter from uncalibrated RMv1 baselines.
    """
    scenarios: list[Scenario] = []
    sorted_rms = sorted(risk_models, key=lambda rm: rm.sequence_number)
    for rm in sorted_rms:
        applicable = app_codes_by_rm.get(rm.id, set())
        fractions = calculate_prospective_fractions(applicable, proposed_maturity_map, rule_lookup)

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
                confidence=rm.baseline_confidence,
            )
        )
    return scenarios


# --- Simulation Runner & Metric Extraction (Slice 62.2) ---

def extract_distribution_metrics(total_loss: np.ndarray) -> ProspectiveDistributionMetrics:
    """Extracts summary distribution metrics (Mean/EAL, Median, P95, P99) from 1D trial losses."""
    return ProspectiveDistributionMetrics(
        eal_mean=float(np.mean(total_loss)),
        eal_median=float(np.median(total_loss)),
        p95=float(np.percentile(total_loss, 95)),
        p99=float(np.percentile(total_loss, 99)),
    )


def run_prospective_simulation(
    scenarios: list[Scenario],
    fx_min: float,
    fx_ml: float,
    fx_max: float,
    base_fx: float,
    correlation_matrix: np.ndarray | None,
    cascade_rules: list,
    trials: int = DEFAULT_TRIALS,
    seed: int = DEFAULT_SEED,
    correlated: bool = DEFAULT_CORRELATED,
) -> Any:
    """Executes the authoritative Monte Carlo engine for a prospective state."""
    return run_simulation(
        scenarios=scenarios,
        fx_min=fx_min,
        fx_ml=fx_ml,
        fx_max=fx_max,
        base_fx=base_fx,
        n_trials=trials,
        seed=seed,
        correlation_matrix=correlation_matrix if correlated else None,
        cascade_rules=cascade_rules,
    )


# --- Application / Service Boundary Helper (QUAN-62 Reconciliation) ---

def resolve_and_authorize_assessment(
    db: Session,
    assessment: Assessment | uuid.UUID,
    organisation_id: uuid.UUID | None = None,
) -> Assessment:
    """
    Application/service boundary: resolves an Assessment from UUID and enforces tenant isolation.
    Follows the approved pipeline:
        authenticate -> authorize -> resolve tenant -> load authorised Assessment.
    Precedes invocation of the pure prospective-risk domain calculation.
    """
    if isinstance(assessment, uuid.UUID):
        assessment_obj = db.get(Assessment, assessment)
        if assessment_obj is None:
            raise AssessmentNotFoundError(f"Assessment {assessment} not found.")
    elif isinstance(assessment, Assessment):
        assessment_obj = assessment
    else:
        raise TypeError(
            f"Expected Assessment instance or UUID, got {type(assessment).__name__}."
        )

    if organisation_id is not None and assessment_obj.organisation_id != organisation_id:
        raise TenantAccessDeniedError(
            f"Assessment {assessment_obj.id} does not belong to organisation {organisation_id}."
        )

    return assessment_obj


# --- Service Orchestration (Slice 62.3) ---

def evaluate_prospective_risk(
    db: Session,
    assessment: Assessment,
    proposal: list[ProposedControlMaturity] | list[dict] | None = None,
    reporting_currency: str = REPORTING_CURRENCY_DEFAULT,
    trials: int = DEFAULT_TRIALS,
    seed: int = DEFAULT_SEED,
    correlated: bool = DEFAULT_CORRELATED,
) -> ProspectiveRiskEvaluationResult:
    """
    Evaluates the prospective financial risk distribution resulting from one or more
    proposed control maturity adjustments against an approved assessment.

    Reconstructs the future state from RMv1 baselines and mapping rules exactly once,
    executes quantivis_core.simulation.run_simulation, and returns the resulting
    distribution and deltas against the approved residual baseline.

    Strictly transient: zero writes or mutations to the database.
    Domain calculation: receives an already-authorized Assessment; RBAC and tenant authorization
    are strictly handled at the application boundary (resolve_and_authorize_assessment).
    """
    # 1. Require already-authorized Assessment instance
    if not isinstance(assessment, Assessment):
        raise TypeError(
            f"evaluate_prospective_risk requires an authorized Assessment instance, "
            f"got {type(assessment).__name__}. Use resolve_and_authorize_assessment() "
            f"at the application boundary."
        )
    assessment_obj = assessment

    # 2. Enforce Review Gate Approval
    if assessment_obj.status in ("draft", "calibrated"):
        raise AssessmentNotApprovedError(
            f"Assessment {assessment_obj.id} is in '{assessment_obj.status}' status. "
            f"Prospective analysis requires an approved assessment."
        )
    if assessment_obj.status not in ("approved", "simulated"):
        raise AssessmentNotApprovedError(
            f"Assessment {assessment_obj.id} has unapproved status '{assessment_obj.status}'."
        )

    # 3. Validate Pinned Knowledge Base Version
    if not assessment_obj.knowledge_base_version_id:
        raise KnowledgeBaseVersionNotFoundError(
            f"Assessment {assessment_obj.id} is not pinned to a KnowledgeBaseVersion."
        )
    kb = db.get(KnowledgeBaseVersion, assessment_obj.knowledge_base_version_id)
    if kb is None:
        raise KnowledgeBaseVersionNotFoundError(
            f"KnowledgeBaseVersion {assessment_obj.knowledge_base_version_id} not found."
        )

    # 4. Enforce Calibrated Scenarios Existence
    calibrated_scenarios_count = (
        db.query(CalibratedScenario)
        .filter(CalibratedScenario.assessment_id == assessment_obj.id)
        .count()
    )
    if calibrated_scenarios_count == 0:
        raise AssessmentNotCalibratedError(
            f"Assessment {assessment_obj.id} has no calibrated scenarios."
        )

    # 5. Normalize Proposal
    proposal_items: list[ProposedControlMaturity] = []
    if proposal:
        for item in proposal:
            if isinstance(item, ProposedControlMaturity):
                proposal_items.append(item)
            elif isinstance(item, dict):
                proposal_items.append(ProposedControlMaturity(**item))
            else:
                raise ValueError(f"Invalid proposal item type: {type(item)}")

    # 6. Resolve Current Posture & Validate Proposal
    control_maturity = _resolve_control_maturity(db, assessment_obj)
    current_maturity_map = {c: mat for c, (mat, _) in control_maturity.items()}
    valid_control_codes = set(current_maturity_map.keys())

    validate_proposed_controls(proposal_items, valid_control_codes)
    proposed_maturity_map = build_complete_proposed_maturity_map(
        current_maturity_map, proposal_items
    )

    # 7. Check In-Memory LRU Cache
    latest_sim_run = (
        db.query(SimulationRun)
        .filter(SimulationRun.assessment_id == assessment_obj.id)
        .order_by(SimulationRun.completed_at.desc())
        .first()
    )
    latest_sim_run_id = latest_sim_run.id if latest_sim_run is not None else None

    sorted_proposed_tuple = tuple(sorted(proposed_maturity_map.items()))
    cache_key = (
        assessment_obj.id,
        kb.id,
        sorted_proposed_tuple,
        trials,
        seed,
        correlated,
        latest_sim_run_id,
    )
    if cache_key in _PROSPECTIVE_CACHE:
        _PROSPECTIVE_CACHE.move_to_end(cache_key)
        return _PROSPECTIVE_CACHE[cache_key].model_copy(update={"is_cached": True})

    # 8. Load Preserved Simulation Inputs (Cascades, Correlation Matrix, and Scenarios)
    sim_inputs = load_simulation_inputs(db, assessment_obj.id)
    calibrated_scenarios = sim_inputs["scenarios"]
    cascade_rules = sim_inputs["cascade_rules"]
    correlation_matrix = sim_inputs["correlation_matrix"]

    fx_min = float(kb.fx_min)
    fx_ml = float(kb.fx_ml)
    fx_max = float(kb.fx_max)
    base_fx = float(kb.base_fx)

    # Load assessment risk models strictly ordered by sequence_number
    calibrated_cs = (
        db.query(CalibratedScenario)
        .filter(CalibratedScenario.assessment_id == assessment_obj.id)
        .order_by(CalibratedScenario.sequence_number)
        .all()
    )
    risk_models = [db.get(RiskModel, cs.risk_model_id) for cs in calibrated_cs]

    for rm in risk_models:
        if rm.knowledge_base_version_id != kb.id:
            raise KnowledgeBaseVersionMismatchError(
                f"RiskModel {rm.code} does not match assessment's pinned KB {kb.id}."
            )

    # 9. Establish Current Residual Baseline Metrics
    if (
        latest_sim_run is not None
        and latest_sim_run.eal_mean is not None
        and latest_sim_run.trials == trials
        and latest_sim_run.seed == seed
        and latest_sim_run.correlated == correlated
    ):
        current_residual_metrics = ProspectiveDistributionMetrics(
            eal_mean=float(latest_sim_run.eal_mean),
            eal_median=float(latest_sim_run.eal_median),
            p95=float(latest_sim_run.p95),
            p99=float(latest_sim_run.p99),
        )
        sim_scenario_rows = (
            db.query(SimulationScenarioResult)
            .filter(SimulationScenarioResult.simulation_run_id == latest_sim_run.id)
            .all()
        )
        rm_id_to_code = {rm.id: rm.code for rm in risk_models}
        current_scenario_means = {
            rm_id_to_code[row.risk_model_id]: float(row.mean)
            for row in sim_scenario_rows
            if row.risk_model_id in rm_id_to_code
        }
    else:
        current_sim_result = run_prospective_simulation(
            scenarios=calibrated_scenarios,
            fx_min=fx_min,
            fx_ml=fx_ml,
            fx_max=fx_max,
            base_fx=base_fx,
            correlation_matrix=correlation_matrix,
            cascade_rules=cascade_rules,
            trials=trials,
            seed=seed,
            correlated=correlated,
        )
        current_residual_metrics = extract_distribution_metrics(current_sim_result.total_loss)
        current_scenario_means = {
            code: float(np.mean(losses))
            for code, losses in current_sim_result.per_scenario_losses.items()
        }

    # 10. Evaluate Prospective Future State
    is_no_op = (proposed_maturity_map == current_maturity_map)
    if is_no_op:
        prospective_metrics = current_residual_metrics
        delta_eal = 0.0
        delta_p95 = 0.0
        delta_p99 = 0.0
        scenarios_out = [
            ProspectiveScenarioDelta(
                scenario_code=rm.code,
                scenario_name=rm.name,
                current_mean=current_scenario_means.get(rm.code, 0.0),
                prospective_mean=current_scenario_means.get(rm.code, 0.0),
                delta_mean=0.0,
            )
            for rm in risk_models
        ]
    else:
        app_codes_by_rm = {rm.id: _applicable_control_codes(db, rm.id) for rm in risk_models}
        rule_lookup = _load_fair_mapping_rule_lookup(db, assessment_obj)
        prospective_scenarios = build_prospective_scenarios(
            risk_models=risk_models,
            app_codes_by_rm=app_codes_by_rm,
            proposed_maturity_map=proposed_maturity_map,
            rule_lookup=rule_lookup,
        )
        prospective_sim_result = run_prospective_simulation(
            scenarios=prospective_scenarios,
            fx_min=fx_min,
            fx_ml=fx_ml,
            fx_max=fx_max,
            base_fx=base_fx,
            correlation_matrix=correlation_matrix,
            cascade_rules=cascade_rules,
            trials=trials,
            seed=seed,
            correlated=correlated,
        )
        prospective_metrics = extract_distribution_metrics(prospective_sim_result.total_loss)
        delta_eal = current_residual_metrics.eal_mean - prospective_metrics.eal_mean
        delta_p95 = current_residual_metrics.p95 - prospective_metrics.p95
        delta_p99 = current_residual_metrics.p99 - prospective_metrics.p99

        scenarios_out = []
        for rm in risk_models:
            c_mean = current_scenario_means.get(rm.code, 0.0)
            p_mean = float(np.mean(prospective_sim_result.per_scenario_losses[rm.code]))
            scenarios_out.append(
                ProspectiveScenarioDelta(
                    scenario_code=rm.code,
                    scenario_name=rm.name,
                    current_mean=c_mean,
                    prospective_mean=p_mean,
                    delta_mean=c_mean - p_mean,
                )
            )

    # 11. Assemble Final Result & Update LRU Cache
    result = ProspectiveRiskEvaluationResult(
        assessment_id=assessment_obj.id,
        knowledge_base_version_id=kb.id,
        reporting_currency=reporting_currency,
        trials=trials,
        seed=seed,
        correlated=correlated,
        is_cached=False,
        current_residual=current_residual_metrics,
        prospective_future=prospective_metrics,
        delta_eal=delta_eal,
        delta_p95=delta_p95,
        delta_p99=delta_p99,
        scenarios=scenarios_out,
        proposed_controls_evaluated=proposal_items,
    )

    if cache_key in _PROSPECTIVE_CACHE:
        _PROSPECTIVE_CACHE.move_to_end(cache_key)
    else:
        while len(_PROSPECTIVE_CACHE) >= _CACHE_MAX_SIZE:
            _PROSPECTIVE_CACHE.popitem(last=False)
    _PROSPECTIVE_CACHE[cache_key] = result

    return result
