"""
QUAN-15 Phase 1: the adapter mapping Postgres's persisted calibration
output (CalibratedScenario, CalibratedCascadeRule, CalibratedCorrelation)
into quantivis_core's typed inputs (Scenario, CascadeRule, a correlation
matrix). This module maps and validates; it does not call
run_simulation() itself and does not decide when a simulation may run
(that's Phase 3's endpoint/gate, not built here) and does not persist
anything (Phase 2, not built here).

Module boundary, matching the existing calibration_engine.py /
calibration_reader.py precedent: pure mapping functions (build_scenario,
build_cascade_rule, build_correlation_matrix) are unit-testable against
known inputs/outputs without a database; load_simulation_inputs() is the
one function that actually queries Postgres, ordering by sequence_number
(the ordering contract, QUAN-5) and calling the pure functions per row.

Scope boundary (QUAN-15 investigation, decisions 3-4): FX parameters
come from KnowledgeBaseVersion (ADR-016), not from here. business_
interruption and defence_failures are explicitly out of scope (QUAN-43)
-- load_simulation_inputs() never populates them, run_simulation()'s own
defaults (None -> {} / []) apply.
"""
from __future__ import annotations

import uuid

import numpy as np
from sqlalchemy.orm import Session

from app.assessment_models import CalibratedCascadeRule, CalibratedCorrelation, CalibratedScenario
from app.knowledge_models import CascadeRuleDefault, CorrelationDefault, RiskModel
from quantivis_core.types import CascadeRule, Scenario

# Every CalibratedScenario column that quantivis_core.types.Scenario
# requires as a non-Optional float, checked for completeness before
# mapping -- mirrors calibration_engine.py's BASELINE_COLUMNS pattern.
# Currently unreachable: calibration_engine.py's own unconditional
# float() casts on these same source columns (RiskModel.baseline_*)
# already raise before a NULL could ever be persisted here, and the
# real seed data has zero NULLs today. Built anyway, per QUAN-15
# decision 1, for the same reason calibration_engine.py's own defensive
# checks exist -- a future incomplete Knowledge Base row should fail
# loudly with a named error, not a bare AttributeError/TypeError deep
# inside quantivis_core construction.
REQUIRED_CALIBRATED_SCENARIO_COLUMNS = (
    "fx_share",
    "secondary_probability",
    "secondary_loss_min",
    "secondary_loss_ml",
    "secondary_loss_max",
)

REQUIRED_BASELINE_SCENARIO_COLUMNS = (
    "baseline_tef_min",
    "baseline_tef_ml",
    "baseline_tef_max",
    "baseline_vulnerability",
    "baseline_primary_loss_min",
    "baseline_primary_loss_ml",
    "baseline_primary_loss_max",
    "baseline_fx_share",
    "baseline_secondary_probability",
    "baseline_secondary_loss_min",
    "baseline_secondary_loss_ml",
    "baseline_secondary_loss_max",
)


class SimulationAdapterError(Exception):
    """Base class for all simulation_adapter errors."""


class MissingCalibratedValueError(SimulationAdapterError):
    """Raised when a CalibratedScenario is missing a value quantivis_core.
    types.Scenario requires as non-Optional. Mirrors calibration_engine.
    py's MissingBaselineError -- same defensive-check reasoning, applied
    one layer downstream."""


class MissingBaselineValueError(SimulationAdapterError):
    """Raised when a RiskModel is missing a baseline value quantivis_core.
    types.Scenario requires for Reference Model v1 simulation."""


class ScenarioReferenceNotInAssessmentError(SimulationAdapterError):
    """Raised when a CalibratedCascadeRule or CalibratedCorrelation row
    references a scenario_id that isn't among the assessment's own
    CalibratedScenario rows. Unlike a merely-missing correlation pair
    (decision 2 -- defaults to 0.0, both codes ARE in the scenario set),
    this is a genuine data-integrity anomaly, not a legitimate future
    partial-risk-model-selection case -- every cascade/correlation row
    is itself scoped to assessment_id, so both its scenario references
    should always resolve within that same assessment's own scenarios.
    Fails loudly with a named error rather than a bare KeyError on a
    UUID, or a silent skip that would quietly produce a wrong-shaped
    correlation matrix."""


def build_scenario(calibrated_scenario: CalibratedScenario, risk_model: RiskModel) -> Scenario:
    """Map one CalibratedScenario (+ its RiskModel, for code/name --
    CalibratedScenario carries neither directly) to a quantivis_core
    Scenario. Raises MissingCalibratedValueError if any field
    quantivis_core requires as non-Optional is NULL in Postgres."""
    missing = [
        column for column in REQUIRED_CALIBRATED_SCENARIO_COLUMNS
        if getattr(calibrated_scenario, column) is None
    ]
    if missing:
        raise MissingCalibratedValueError(
            f"CalibratedScenario {calibrated_scenario.id} is missing required value(s) "
            f"{missing} -- cannot build a quantivis_core Scenario without them."
        )

    return Scenario(
        code=risk_model.code,
        name=risk_model.name,
        sequence_number=calibrated_scenario.sequence_number,
        tef_min=float(calibrated_scenario.tef_min),
        tef_ml=float(calibrated_scenario.tef_ml),
        tef_max=float(calibrated_scenario.tef_max),
        vulnerability=float(calibrated_scenario.vulnerability),
        primary_loss_min=float(calibrated_scenario.primary_loss_min),
        primary_loss_ml=float(calibrated_scenario.primary_loss_ml),
        primary_loss_max=float(calibrated_scenario.primary_loss_max),
        fx_share=float(calibrated_scenario.fx_share),
        secondary_probability=float(calibrated_scenario.secondary_probability),
        secondary_loss_min=float(calibrated_scenario.secondary_loss_min),
        secondary_loss_ml=float(calibrated_scenario.secondary_loss_ml),
        secondary_loss_max=float(calibrated_scenario.secondary_loss_max),
        confidence=calibrated_scenario.confidence,
    )


def build_baseline_scenario(risk_model: RiskModel) -> Scenario:
    """Map one RiskModel's Reference Model v1 baseline values to a quantivis_core
    Scenario. Raises MissingBaselineValueError if any field quantivis_core
    requires as non-Optional is NULL in Postgres."""
    missing = [
        column for column in REQUIRED_BASELINE_SCENARIO_COLUMNS
        if getattr(risk_model, column) is None
    ]
    if missing:
        raise MissingBaselineValueError(
            f"RiskModel {risk_model.id} ({risk_model.code}) is missing required baseline value(s) "
            f"{missing} -- cannot build a quantivis_core Scenario without them."
        )

    return Scenario(
        code=risk_model.code,
        name=risk_model.name,
        sequence_number=risk_model.sequence_number,
        tef_min=float(risk_model.baseline_tef_min),
        tef_ml=float(risk_model.baseline_tef_ml),
        tef_max=float(risk_model.baseline_tef_max),
        vulnerability=float(risk_model.baseline_vulnerability),
        primary_loss_min=float(risk_model.baseline_primary_loss_min),
        primary_loss_ml=float(risk_model.baseline_primary_loss_ml),
        primary_loss_max=float(risk_model.baseline_primary_loss_max),
        fx_share=float(risk_model.baseline_fx_share),
        secondary_probability=float(risk_model.baseline_secondary_probability),
        secondary_loss_min=float(risk_model.baseline_secondary_loss_min),
        secondary_loss_ml=float(risk_model.baseline_secondary_loss_ml),
        secondary_loss_max=float(risk_model.baseline_secondary_loss_max),
        confidence=risk_model.baseline_confidence,
    )


def build_cascade_rule(calibrated_cascade_rule: CalibratedCascadeRule, trigger_code: str, affected_code: str) -> CascadeRule:
    """Map one CalibratedCascadeRule to a quantivis_core CascadeRule.
    trigger_code/affected_code are the RiskModel.code values already
    resolved by the caller (CalibratedCascadeRule stores scenario_id FKs,
    not codes directly) -- quantivis_core.cascades.apply_cascade_rules
    resolves code -> scenario index itself; this function only needs to
    supply matching codes, per QUAN-15's investigation (section A)."""
    return CascadeRule(
        trigger_code=trigger_code,
        affected_code=affected_code,
        uplift=float(calibrated_cascade_rule.uplift),
        sequence_number=calibrated_cascade_rule.sequence_number,
    )


def build_correlation_matrix(scenario_codes: list[str], correlations: list[tuple[str, str, float]]) -> np.ndarray:
    """Build the n x n correlation matrix quantivis_core.correlation.
    draw_correlated_shocks expects -- entirely positional (no code-
    awareness inside quantivis_core itself, confirmed in the QUAN-15
    investigation), so row/column i here corresponds exactly to
    scenario_codes[i]. A pair with no CalibratedCorrelation row defaults
    to 0.0 (uncorrelated), per QUAN-15 decision 2 -- currently
    unreachable (28/28 real pairs exist today) but built for future
    Knowledge Base completeness gaps, same reasoning as decision 1's
    defensive scenario check. This is the ONLY case decision 2 covers:
    a missing pair between two codes that ARE both present in
    scenario_codes.

    A tuple naming a code that isn't in scenario_codes at all is a
    different, more serious situation -- silently skipped here (this
    function's own defence-in-depth for direct/synthetic use), but
    load_simulation_inputs() below never actually lets a call reach this
    path with such a tuple: it resolves every scenario_id to a code
    itself and raises ScenarioReferenceNotInAssessmentError first, since
    that situation is a genuine data-integrity anomaly (a correlation/
    cascade row pointing outside its own assessment), not a legitimate
    "scenario not selected" case decision 2 was ever about.

    correlations is a list of (scenario_a_code, scenario_b_code,
    coefficient) tuples -- already resolved from CalibratedCorrelation's
    scenario_id FKs by the caller, same code-resolution split as
    build_cascade_rule.
    """
    n = len(scenario_codes)
    index_by_code = {code: i for i, code in enumerate(scenario_codes)}
    matrix = np.eye(n)

    for code_a, code_b, coefficient in correlations:
        i = index_by_code.get(code_a)
        j = index_by_code.get(code_b)
        if i is None or j is None:
            continue
        matrix[i, j] = coefficient
        matrix[j, i] = coefficient

    return matrix


def load_simulation_inputs(db: Session, assessment_id: uuid.UUID) -> dict:
    """The one function in this module that actually queries Postgres.
    Orders by sequence_number throughout (the ordering contract, QUAN-5)
    and calls the pure mapping functions above per row. Returns a dict
    with 'scenarios' (list[Scenario], ordered) and 'cascade_rules'
    (list[CascadeRule], ordered) and 'correlation_matrix' (np.ndarray,
    positionally aligned with 'scenarios') -- exactly the three mapped
    inputs quantivis_core.simulation.run_simulation() needs beyond the
    KB-level FX values (ADR-016, read separately) and the fixed
    trials/seed (SimulationRun's own schema defaults, QUAN-15 decision
    5) -- not this module's concern.
    """
    calibrated_scenarios = (
        db.query(CalibratedScenario)
        .filter(CalibratedScenario.assessment_id == assessment_id)
        .order_by(CalibratedScenario.sequence_number)
        .all()
    )
    risk_models_by_id = {
        cs.risk_model_id: db.get(RiskModel, cs.risk_model_id) for cs in calibrated_scenarios
    }

    scenarios = [
        build_scenario(cs, risk_models_by_id[cs.risk_model_id])
        for cs in calibrated_scenarios
    ]
    scenario_code_by_id = {
        cs.id: risk_models_by_id[cs.risk_model_id].code for cs in calibrated_scenarios
    }

    def resolve_scenario_code(scenario_id: uuid.UUID, source_table: str, source_row_id: uuid.UUID) -> str:
        code = scenario_code_by_id.get(scenario_id)
        if code is None:
            raise ScenarioReferenceNotInAssessmentError(
                f"{source_table} row {source_row_id} references scenario_id {scenario_id}, "
                f"which is not among assessment {assessment_id}'s own CalibratedScenario rows -- "
                "a data-integrity anomaly, not a legitimate partial-scenario-selection case."
            )
        return code

    cascade_rows = (
        db.query(CalibratedCascadeRule)
        .filter(CalibratedCascadeRule.assessment_id == assessment_id)
        .order_by(CalibratedCascadeRule.sequence_number)
        .all()
    )
    cascade_rules = [
        build_cascade_rule(
            row,
            trigger_code=resolve_scenario_code(row.trigger_scenario_id, "CalibratedCascadeRule", row.id),
            affected_code=resolve_scenario_code(row.affected_scenario_id, "CalibratedCascadeRule", row.id),
        )
        for row in cascade_rows
    ]

    correlation_rows = (
        db.query(CalibratedCorrelation)
        .filter(CalibratedCorrelation.assessment_id == assessment_id)
        .all()
    )
    correlations = [
        (
            resolve_scenario_code(row.scenario_a_id, "CalibratedCorrelation", row.id),
            resolve_scenario_code(row.scenario_b_id, "CalibratedCorrelation", row.id),
            float(row.coefficient),
        )
        for row in correlation_rows
    ]
    correlation_matrix = build_correlation_matrix([s.code for s in scenarios], correlations)

    return {
        "scenarios": scenarios,
        "cascade_rules": cascade_rules,
        "correlation_matrix": correlation_matrix,
    }


def load_baseline_simulation_inputs(db: Session, kb_version_id: uuid.UUID) -> dict:
    """Load Reference Model v1 baseline simulation inputs for a KnowledgeBaseVersion.
    Orders by sequence_number throughout (the ordering contract, QUAN-5).
    Returns dict with 'scenarios' (list[Scenario], ordered), 'cascade_rules'
    (list[CascadeRule], ordered), and 'correlation_matrix' (np.ndarray,
    positionally aligned with 'scenarios') -- matching the exact structure
    load_simulation_inputs() produces for calibrated runs.
    """
    risk_models = (
        db.query(RiskModel)
        .filter(RiskModel.knowledge_base_version_id == kb_version_id)
        .order_by(RiskModel.sequence_number)
        .all()
    )
    if not risk_models:
        raise SimulationAdapterError(
            f"KnowledgeBaseVersion {kb_version_id} has no risk models -- cannot build baseline simulation inputs."
        )

    scenarios = [build_baseline_scenario(rm) for rm in risk_models]
    code_by_risk_model_id = {rm.id: rm.code for rm in risk_models}

    cascade_defaults = (
        db.query(CascadeRuleDefault)
        .filter(CascadeRuleDefault.knowledge_base_version_id == kb_version_id)
        .order_by(CascadeRuleDefault.sequence_number)
        .all()
    )
    cascade_rules = [
        CascadeRule(
            trigger_code=code_by_risk_model_id[c.trigger_risk_model_id],
            affected_code=code_by_risk_model_id[c.affected_risk_model_id],
            uplift=float(c.default_uplift_min),
            sequence_number=c.sequence_number,
        )
        for c in cascade_defaults
    ]

    correlation_defaults = (
        db.query(CorrelationDefault)
        .filter(CorrelationDefault.knowledge_base_version_id == kb_version_id)
        .all()
    )
    correlations = [
        (
            code_by_risk_model_id[c.risk_model_a_id],
            code_by_risk_model_id[c.risk_model_b_id],
            float(c.default_coefficient_min),
        )
        for c in correlation_defaults
    ]
    correlation_matrix = build_correlation_matrix([s.code for s in scenarios], correlations)

    return {
        "scenarios": scenarios,
        "cascade_rules": cascade_rules,
        "correlation_matrix": correlation_matrix,
    }

