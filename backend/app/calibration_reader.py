"""
QUAN-39: the Calibration Reader (backend read slice for the Review Gate).

Strictly read-only: database reads, joins, and assembly of the ALREADY-
PERSISTED calibration result into the response shape. This module never
decides anything -- it never queries fair_mapping_rule_applicability to
determine which rules apply, never re-resolves AssessmentControlResponse
maturity levels, and never calls calibration_engine.calibrate_assessment.
Everything it returns was already decided and written by
calibration_engine.py at calibration time; this module only re-reads and
re-shapes it.

Module boundary, per the approved plan:
    app/routers/assessments.py  -- HTTP routing, auth, response handling
    app/calibration_reader.py   -- DB reads/joins/assembly (this file)
    app/calibration_engine.py   -- calibration calculations only (untouched)

Centralized DB-name -> API-name translation (approved requirement: this
must not emerge implicitly from serialization logic). Every
target_parameter this codebase has must appear here explicitly -- a
future 4th parameter that isn't added to this dict will KeyError loudly
rather than silently surface under its raw DB name.
"""
from __future__ import annotations

import logging
import math
import uuid

from pydantic import BaseModel
from sqlalchemy.orm import Session

from app.assessment_models import (
    Assessment,
    CalibratedCascadeRule,
    CalibratedCorrelation,
    CalibratedScenario,
    CalibrationAppliedRule,
)
from app.knowledge_models import FairMappingRule, RiskModel

logger = logging.getLogger(__name__)

DRAFT_STATUS = "draft"

# Centralized DB target_parameter -> API field name. Every value in
# fair_mapping_rules.target_parameter must have an entry here.
TARGET_PARAMETER_API_NAMES: dict[str, str] = {
    "vulnerability": "vulnerability",
    "tef": "tef",
    "primary_loss_ml": "primary_loss",
}

_CONSISTENCY_REL_TOL = 1e-6
_CONSISTENCY_ABS_TOL = 1e-9


class CalibrationReadError(Exception):
    """Base class for all calibration_reader errors."""


class NoCalibrationExistsError(CalibrationReadError):
    """Raised when an assessment has never been calibrated (the ordinary,
    expected case for a draft assessment -- zero CalibratedScenario rows)."""


class InconsistentCalibrationStateError(CalibrationReadError):
    """Raised when persisted calibration data doesn't hold together: a
    non-draft status with zero CalibratedScenario rows, a derived
    residual_exposure_fraction that doesn't reconcile with the persisted
    calibrated value, or missing data needed to even compute that check.
    This should never happen given calibration_engine.py's own
    atomicity guarantees -- if it does, it's a real data-integrity
    problem, not something to silently paper over."""


# --- response models ------------------------------------------------------

class ContributingRuleOut(BaseModel):
    fair_mapping_rule_id: uuid.UUID
    control_code: str
    maturity_level: str
    adjustment_value: float
    basis: str
    rationale: str
    source_citation: str
    answer_source: str


class ScalarValueOut(BaseModel):
    value: float


class MinMlMaxValueOut(BaseModel):
    min: float
    ml: float
    max: float


class ParameterOut(BaseModel):
    target_parameter: str
    baseline: ScalarValueOut | MinMlMaxValueOut
    calibrated: ScalarValueOut | MinMlMaxValueOut
    residual_exposure_fraction: float
    contributing_rules: list[ContributingRuleOut]


class CalibratedScenarioOut(BaseModel):
    id: uuid.UUID
    sequence_number: int
    code: str
    name: str
    parameters: list[ParameterOut]
    fx_share: float | None
    secondary_probability: float | None
    secondary_loss_min: float | None
    secondary_loss_ml: float | None
    secondary_loss_max: float | None
    confidence: str | None


class CalibratedCascadeOut(BaseModel):
    trigger_risk_model_code: str
    affected_risk_model_code: str
    uplift: float
    sequence_number: int


class CalibratedCorrelationOut(BaseModel):
    scenario_a_code: str
    scenario_b_code: str
    coefficient: float


class AssessmentCalibrationOut(BaseModel):
    assessment_id: uuid.UUID
    status: str
    scenarios: list[CalibratedScenarioOut]
    cascades: list[CalibratedCascadeOut]
    correlations: list[CalibratedCorrelationOut]


# --- assembly ---------------------------------------------------------------

def get_assessment_calibration(db: Session, assessment: Assessment) -> AssessmentCalibrationOut:
    scenarios = (
        db.query(CalibratedScenario)
        .filter(CalibratedScenario.assessment_id == assessment.id)
        .order_by(CalibratedScenario.sequence_number)
        .all()
    )

    if not scenarios:
        if assessment.status == DRAFT_STATUS:
            raise NoCalibrationExistsError("No calibration exists for this assessment.")
        raise InconsistentCalibrationStateError(
            f"Assessment {assessment.id} has status {assessment.status!r} (implies calibration "
            "should exist) but zero CalibratedScenario rows are present."
        )

    try:
        scenario_outs = [_build_scenario_out(db, scenario) for scenario in scenarios]
        cascades_out = _build_cascades_out(db, assessment.id)
        correlations_out = _build_correlations_out(db, assessment.id)
    except (TypeError, ValueError) as exc:
        # Covers unexpected None/missing values needed to even compute the
        # consistency check below -- treated as the same class of
        # data-integrity problem as a derived/persisted mismatch, not a
        # separate bug category.
        raise InconsistentCalibrationStateError(
            f"Assessment {assessment.id}: could not assemble calibration detail from persisted data."
        ) from exc

    return AssessmentCalibrationOut(
        assessment_id=assessment.id,
        status=assessment.status,
        scenarios=scenario_outs,
        cascades=cascades_out,
        correlations=correlations_out,
    )


def _build_scenario_out(db: Session, scenario: CalibratedScenario) -> CalibratedScenarioOut:
    risk_model = db.get(RiskModel, scenario.risk_model_id)

    applied = (
        db.query(CalibrationAppliedRule, FairMappingRule)
        .join(FairMappingRule, FairMappingRule.id == CalibrationAppliedRule.fair_mapping_rule_id)
        .filter(CalibrationAppliedRule.calibrated_scenario_id == scenario.id)
        .all()
    )
    by_db_parameter: dict[str, list[tuple[CalibrationAppliedRule, FairMappingRule]]] = {}
    for applied_rule, rule in applied:
        by_db_parameter.setdefault(rule.target_parameter, []).append((applied_rule, rule))

    parameters = [
        _build_scalar_parameter(
            db_target_parameter="vulnerability",
            baseline=risk_model.baseline_vulnerability,
            calibrated=scenario.vulnerability,
            contributing=by_db_parameter.get("vulnerability", []),
        ),
        _build_min_ml_max_parameter(
            db_target_parameter="tef",
            baseline=(risk_model.baseline_tef_min, risk_model.baseline_tef_ml, risk_model.baseline_tef_max),
            calibrated=(scenario.tef_min, scenario.tef_ml, scenario.tef_max),
            contributing=by_db_parameter.get("tef", []),
        ),
        _build_min_ml_max_parameter(
            db_target_parameter="primary_loss_ml",
            baseline=(
                risk_model.baseline_primary_loss_min,
                risk_model.baseline_primary_loss_ml,
                risk_model.baseline_primary_loss_max,
            ),
            calibrated=(scenario.primary_loss_min, scenario.primary_loss_ml, scenario.primary_loss_max),
            contributing=by_db_parameter.get("primary_loss_ml", []),
        ),
    ]

    return CalibratedScenarioOut(
        id=scenario.id,
        sequence_number=scenario.sequence_number,
        code=risk_model.code,
        name=risk_model.name,
        parameters=parameters,
        fx_share=_maybe_float(scenario.fx_share),
        secondary_probability=_maybe_float(scenario.secondary_probability),
        secondary_loss_min=_maybe_float(scenario.secondary_loss_min),
        secondary_loss_ml=_maybe_float(scenario.secondary_loss_ml),
        secondary_loss_max=_maybe_float(scenario.secondary_loss_max),
        confidence=scenario.confidence,
    )


def _derive_fraction_and_rules(
    contributing: list[tuple[CalibrationAppliedRule, FairMappingRule]],
) -> tuple[float, list[ContributingRuleOut]]:
    """Multiplies the persisted contributing rules' adjustment_values --
    the exact same reduction calibration_engine.py's own
    _calibrate_risk_model already performed over these same rows to
    produce the persisted calibrated value. Never queries
    fair_mapping_rule_applicability or re-resolves anything -- the rule
    list itself is exactly what was already recorded, not re-derived."""
    fraction = 1.0
    rules_out = []
    for applied_rule, rule in sorted(contributing, key=lambda pair: pair[1].control_code):
        fraction *= float(rule.adjustment_value)
        rules_out.append(ContributingRuleOut(
            fair_mapping_rule_id=rule.id,
            control_code=rule.control_code,
            maturity_level=rule.maturity_level,
            adjustment_value=float(rule.adjustment_value),
            basis=rule.basis,
            rationale=rule.rationale,
            source_citation=rule.source_citation,
            answer_source=applied_rule.answer_source,
        ))
    return fraction, rules_out


def _check_consistent(baseline: float, fraction: float, calibrated: float, context: str) -> None:
    expected = baseline * fraction
    if not math.isclose(expected, calibrated, rel_tol=_CONSISTENCY_REL_TOL, abs_tol=_CONSISTENCY_ABS_TOL):
        raise InconsistentCalibrationStateError(
            f"{context}: derived residual_exposure_fraction {fraction} applied to baseline {baseline} "
            f"gives {expected}, but the persisted calibrated value is {calibrated} -- not reconciling "
            "silently, this is a data-integrity problem."
        )


def _build_scalar_parameter(
    db_target_parameter: str, baseline, calibrated, contributing: list[tuple[CalibrationAppliedRule, FairMappingRule]],
) -> ParameterOut:
    baseline_f, calibrated_f = float(baseline), float(calibrated)
    fraction, rules_out = _derive_fraction_and_rules(contributing)
    _check_consistent(baseline_f, fraction, calibrated_f, context=f"{db_target_parameter}")
    return ParameterOut(
        target_parameter=TARGET_PARAMETER_API_NAMES[db_target_parameter],
        baseline=ScalarValueOut(value=baseline_f),
        calibrated=ScalarValueOut(value=calibrated_f),
        residual_exposure_fraction=fraction,
        contributing_rules=rules_out,
    )


def _build_min_ml_max_parameter(
    db_target_parameter: str,
    baseline: tuple,
    calibrated: tuple,
    contributing: list[tuple[CalibrationAppliedRule, FairMappingRule]],
) -> ParameterOut:
    b_min, b_ml, b_max = (float(v) for v in baseline)
    c_min, c_ml, c_max = (float(v) for v in calibrated)
    fraction, rules_out = _derive_fraction_and_rules(contributing)
    _check_consistent(b_min, fraction, c_min, context=f"{db_target_parameter}.min")
    _check_consistent(b_ml, fraction, c_ml, context=f"{db_target_parameter}.ml")
    _check_consistent(b_max, fraction, c_max, context=f"{db_target_parameter}.max")
    return ParameterOut(
        target_parameter=TARGET_PARAMETER_API_NAMES[db_target_parameter],
        baseline=MinMlMaxValueOut(min=b_min, ml=b_ml, max=b_max),
        calibrated=MinMlMaxValueOut(min=c_min, ml=c_ml, max=c_max),
        residual_exposure_fraction=fraction,
        contributing_rules=rules_out,
    )


def _build_cascades_out(db: Session, assessment_id: uuid.UUID) -> list[CalibratedCascadeOut]:
    rows = (
        db.query(CalibratedCascadeRule)
        .filter(CalibratedCascadeRule.assessment_id == assessment_id)
        .order_by(CalibratedCascadeRule.sequence_number)
        .all()
    )
    out = []
    for row in rows:
        trigger_scenario = db.get(CalibratedScenario, row.trigger_scenario_id)
        affected_scenario = db.get(CalibratedScenario, row.affected_scenario_id)
        trigger_rm = db.get(RiskModel, trigger_scenario.risk_model_id)
        affected_rm = db.get(RiskModel, affected_scenario.risk_model_id)
        out.append(CalibratedCascadeOut(
            trigger_risk_model_code=trigger_rm.code,
            affected_risk_model_code=affected_rm.code,
            uplift=float(row.uplift),
            sequence_number=row.sequence_number,
        ))
    return out


def _build_correlations_out(db: Session, assessment_id: uuid.UUID) -> list[CalibratedCorrelationOut]:
    rows = (
        db.query(CalibratedCorrelation)
        .filter(CalibratedCorrelation.assessment_id == assessment_id)
        .all()
    )
    out = []
    for row in rows:
        scenario_a = db.get(CalibratedScenario, row.scenario_a_id)
        scenario_b = db.get(CalibratedScenario, row.scenario_b_id)
        rm_a = db.get(RiskModel, scenario_a.risk_model_id)
        rm_b = db.get(RiskModel, scenario_b.risk_model_id)
        out.append(CalibratedCorrelationOut(
            scenario_a_code=rm_a.code,
            scenario_b_code=rm_b.code,
            coefficient=float(row.coefficient),
        ))
    out.sort(key=lambda c: (c.scenario_a_code, c.scenario_b_code))
    return out


def _maybe_float(value) -> float | None:
    return None if value is None else float(value)
