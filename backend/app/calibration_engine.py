"""
QUAN-13: the Calibration Engine.

Plain backend business logic -- no quantivis_core import, no RNG, no
Monte Carlo. Reads an Assessment's control responses and its pinned
Knowledge Base (RiskModel baselines, FairMappingRule + applicability,
CascadeRuleDefault, CorrelationDefault), and writes the organisation-
specific absolute FAIR parameters (CalibratedScenario), cascade rules
(CalibratedCascadeRule), correlations (CalibratedCorrelation), and an
audit trail of which rules contributed (CalibrationAppliedRule).

Residual Exposure Fraction (docs/fair_mapping_rules_final_v2.md's
"Terminology" section) stays a transient, per-target_parameter
calculation -- never persisted as its own field. What IS persisted is
the audit trail of which FairMappingRule rows contributed and whether
the organisation's answer was explicit or defaulted
(CalibrationAppliedRule) -- see QUAN-13 Phase 4's approved schema
proposal for the reasoning.

Recalibration: allowed only while Assessment.status == "draft" --
attempting to recalibrate a calibrated/in_review/approved/simulated
assessment raises AssessmentNotDraftError, leaving all existing
calibration output completely untouched (ADR-006: approved numbers
must never shift underneath the approval). When recalibration is
permitted, existing CalibratedScenario/CalibratedCascadeRule/
CalibratedCorrelation/CalibrationAppliedRule rows for that assessment
are deleted and replaced entirely, not appended to -- via direct
assessment_id-scoped deletes (all four tables carry assessment_id
directly; no dependency on FK cascade behaviour, since every FK in
this subsystem is ON DELETE NO ACTION).

Atomicity: the whole operation (baseline check, deletes, and new
writes) runs inside one transaction/session. Any exception after the
initial draft-status check rolls back everything via db.rollback() --
no partial CalibratedScenario/CalibratedCascadeRule/
CalibratedCorrelation/CalibrationAppliedRule rows survive, and
Assessment.status is left exactly as it was before the call.
"""
from __future__ import annotations

import uuid

from sqlalchemy.orm import Session

from app.assessment_models import (
    Assessment,
    AssessmentControlResponse,
    AssessmentRiskModelSelection,
    CalibratedCascadeRule,
    CalibratedCorrelation,
    CalibratedScenario,
    CalibrationAppliedRule,
)
from app.knowledge_models import (
    CascadeRuleDefault,
    CorrelationDefault,
    FairMappingRule,
    FairMappingRuleApplicability,
    RiskModel,
)

DRAFT_STATUS = "draft"
CALIBRATED_STATUS = "calibrated"
NOT_IMPLEMENTED_MATURITY = "not_implemented"
ANSWER_SOURCE_EXPLICIT = "explicit"
ANSWER_SOURCE_DEFAULTED = "defaulted_unanswered"

# Every column checked for completeness before any calibration write.
BASELINE_COLUMNS = (
    "baseline_tef_min", "baseline_tef_ml", "baseline_tef_max",
    "baseline_vulnerability",
    "baseline_primary_loss_min", "baseline_primary_loss_ml", "baseline_primary_loss_max",
    "baseline_fx_share",
    "baseline_secondary_probability",
    "baseline_secondary_loss_min", "baseline_secondary_loss_ml", "baseline_secondary_loss_max",
)


class CalibrationError(Exception):
    """Base class for all calibration_engine errors."""


class AssessmentNotDraftError(CalibrationError):
    """Raised when calibration is attempted on a non-draft assessment."""


class MissingBaselineError(CalibrationError):
    """Raised when a selected RiskModel is missing a Reference Model v1 baseline value."""


class InvalidMaturityLevelError(CalibrationError):
    """Raised when a control's resolved maturity level has no matching FairMappingRule."""


def calibrate_assessment(db: Session, assessment: Assessment) -> None:
    """
    Calibrate `assessment` in place: writes CalibratedScenario/
    CalibratedCascadeRule/CalibratedCorrelation/CalibrationAppliedRule
    rows and sets assessment.status to "calibrated". Raises without any
    side effect if the assessment isn't in draft status or if any
    selected RiskModel is missing a baseline value.
    """
    if assessment.status != DRAFT_STATUS:
        raise AssessmentNotDraftError(
            f"Assessment {assessment.id} has status {assessment.status!r}, not {DRAFT_STATUS!r} -- "
            "recalibration is only permitted on a draft assessment."
        )

    risk_models = _load_selected_risk_models(db, assessment)
    _check_baselines_populated(risk_models)
    control_maturity = _resolve_control_maturity(db, assessment)
    rule_lookup = _load_fair_mapping_rule_lookup(db, assessment)

    try:
        _delete_existing_calibration_output(db, assessment)

        scenario_by_risk_model_id: dict[uuid.UUID, CalibratedScenario] = {}
        for risk_model in risk_models:
            calibrated_scenario, applied_rules = _calibrate_risk_model(
                db, assessment, risk_model, control_maturity, rule_lookup
            )
            db.add(calibrated_scenario)
            for applied_rule in applied_rules:
                applied_rule.calibrated_scenario_id = calibrated_scenario.id
                db.add(applied_rule)
            scenario_by_risk_model_id[risk_model.id] = calibrated_scenario
        db.flush()

        _write_calibrated_cascade_rules(db, assessment, scenario_by_risk_model_id)
        db.flush()
        _write_calibrated_correlations(db, assessment, scenario_by_risk_model_id)
        db.flush()

        assessment.status = CALIBRATED_STATUS
        db.commit()
    except Exception:
        db.rollback()
        raise


def _load_selected_risk_models(db: Session, assessment: Assessment) -> list[RiskModel]:
    risk_models = (
        db.query(RiskModel)
        .join(AssessmentRiskModelSelection, AssessmentRiskModelSelection.risk_model_id == RiskModel.id)
        .filter(AssessmentRiskModelSelection.assessment_id == assessment.id)
        .order_by(RiskModel.sequence_number)
        .all()
    )
    for rm in risk_models:
        if rm.knowledge_base_version_id != assessment.knowledge_base_version_id:
            raise CalibrationError(
                f"RiskModel {rm.code!r} (knowledge_base_version_id={rm.knowledge_base_version_id}) does not "
                f"match Assessment {assessment.id}'s pinned knowledge_base_version_id "
                f"({assessment.knowledge_base_version_id}) -- refusing to mix Knowledge Base versions."
            )
    return risk_models


def _check_baselines_populated(risk_models: list[RiskModel]) -> None:
    for rm in risk_models:
        for column in BASELINE_COLUMNS:
            if getattr(rm, column) is None:
                raise MissingBaselineError(
                    f"RiskModel {rm.code!r} is missing baseline value for {column!r} -- "
                    "cannot calibrate until Reference Model v1 baselines are fully populated."
                )


def _resolve_control_maturity(db: Session, assessment: Assessment) -> dict[str, tuple[str, str]]:
    """control_code -> (maturity_level, answer_source), resolved once per assessment.

    Global per control_code within the assessment's OWN pinned KB version,
    not per risk model: an organisation answers a control once for the
    whole assessment; which risk models that control applies to is a
    separate, risk-model-scoped question handled in _calibrate_risk_model.

    Scoped by knowledge_base_version_id -- required, not optional: control
    codes are stable identifiers reused across KB versions by design (see
    RiskModel.code's docstring), so a later KB version can define the same
    (control_code, maturity_level) pair with a different adjustment_value.
    Querying FairMappingRule unscoped would silently risk mixing versions.
    """
    explicit = {
        r.control_code: r.maturity_level
        for r in db.query(AssessmentControlResponse).filter(AssessmentControlResponse.assessment_id == assessment.id)
    }
    all_control_codes = {
        row[0]
        for row in db.query(FairMappingRule.control_code)
        .filter(FairMappingRule.knowledge_base_version_id == assessment.knowledge_base_version_id)
        .distinct()
    }

    result: dict[str, tuple[str, str]] = {}
    for control_code in all_control_codes:
        if control_code in explicit:
            result[control_code] = (explicit[control_code], ANSWER_SOURCE_EXPLICIT)
        else:
            result[control_code] = (NOT_IMPLEMENTED_MATURITY, ANSWER_SOURCE_DEFAULTED)
    return result


def _load_fair_mapping_rule_lookup(db: Session, assessment: Assessment) -> dict[tuple[str, str], FairMappingRule]:
    """Scoped by the assessment's pinned knowledge_base_version_id -- see
    _resolve_control_maturity's docstring for why this scoping is required,
    not optional."""
    rules = db.query(FairMappingRule).filter(
        FairMappingRule.knowledge_base_version_id == assessment.knowledge_base_version_id
    ).all()
    return {(r.control_code, r.maturity_level): r for r in rules}


def _applicable_control_codes(db: Session, risk_model_id: uuid.UUID) -> set[str]:
    rows = (
        db.query(FairMappingRule.control_code)
        .join(FairMappingRuleApplicability, FairMappingRuleApplicability.fair_mapping_rule_id == FairMappingRule.id)
        .filter(FairMappingRuleApplicability.risk_model_id == risk_model_id)
        .distinct()
        .all()
    )
    return {row[0] for row in rows}


def _calibrate_risk_model(
    db: Session,
    assessment: Assessment,
    risk_model: RiskModel,
    control_maturity: dict[str, tuple[str, str]],
    rule_lookup: dict[tuple[str, str], FairMappingRule],
) -> tuple[CalibratedScenario, list[CalibrationAppliedRule]]:
    applicable_codes = _applicable_control_codes(db, risk_model.id)

    contributions: list[tuple[FairMappingRule, str]] = []
    fractions: dict[str, float] = {}

    for control_code in applicable_codes:
        maturity_level, answer_source = control_maturity[control_code]
        rule = rule_lookup.get((control_code, maturity_level))
        if rule is None:
            raise InvalidMaturityLevelError(
                f"No FairMappingRule for control_code={control_code!r}, maturity_level={maturity_level!r} "
                f"(risk_model={risk_model.code!r})."
            )
        fractions[rule.target_parameter] = fractions.get(rule.target_parameter, 1.0) * float(rule.adjustment_value)
        contributions.append((rule, answer_source))

    tef_fraction = fractions.get("tef", 1.0)
    vulnerability_fraction = fractions.get("vulnerability", 1.0)
    primary_loss_fraction = fractions.get("primary_loss_ml", 1.0)

    calibrated_scenario = CalibratedScenario(
        id=uuid.uuid4(),
        assessment_id=assessment.id,
        risk_model_id=risk_model.id,
        sequence_number=risk_model.sequence_number,
        tef_min=float(risk_model.baseline_tef_min) * tef_fraction,
        tef_ml=float(risk_model.baseline_tef_ml) * tef_fraction,
        tef_max=float(risk_model.baseline_tef_max) * tef_fraction,
        vulnerability=float(risk_model.baseline_vulnerability) * vulnerability_fraction,
        primary_loss_min=float(risk_model.baseline_primary_loss_min) * primary_loss_fraction,
        primary_loss_ml=float(risk_model.baseline_primary_loss_ml) * primary_loss_fraction,
        primary_loss_max=float(risk_model.baseline_primary_loss_max) * primary_loss_fraction,
        # No FairMappingRule ever targets these -- straight passthrough, always.
        fx_share=float(risk_model.baseline_fx_share),
        secondary_probability=float(risk_model.baseline_secondary_probability),
        secondary_loss_min=float(risk_model.baseline_secondary_loss_min),
        secondary_loss_ml=float(risk_model.baseline_secondary_loss_ml),
        secondary_loss_max=float(risk_model.baseline_secondary_loss_max),
        confidence=risk_model.baseline_confidence,
    )

    applied_rules = [
        CalibrationAppliedRule(
            id=uuid.uuid4(),
            assessment_id=assessment.id,
            fair_mapping_rule_id=rule.id,
            answer_source=answer_source,
        )
        for rule, answer_source in contributions
    ]
    return calibrated_scenario, applied_rules


def _delete_existing_calibration_output(db: Session, assessment: Assessment) -> None:
    """Assessment-scoped, direct delete on all four tables -- no reliance on FK
    cascade (every FK here is ON DELETE NO ACTION); this is what makes
    delete-and-replace recalibration safe without touching Postgres FK
    behaviour."""
    db.query(CalibrationAppliedRule).filter(CalibrationAppliedRule.assessment_id == assessment.id).delete(
        synchronize_session=False
    )
    db.query(CalibratedCascadeRule).filter(CalibratedCascadeRule.assessment_id == assessment.id).delete(
        synchronize_session=False
    )
    db.query(CalibratedCorrelation).filter(CalibratedCorrelation.assessment_id == assessment.id).delete(
        synchronize_session=False
    )
    db.query(CalibratedScenario).filter(CalibratedScenario.assessment_id == assessment.id).delete(
        synchronize_session=False
    )


def _write_calibrated_cascade_rules(
    db: Session, assessment: Assessment, scenario_by_risk_model_id: dict[uuid.UUID, CalibratedScenario]
) -> None:
    # Scoped by knowledge_base_version_id for the same reason as
    # _load_fair_mapping_rule_lookup -- defense in depth. (Unscoped, this
    # would incidentally still be safe today, since the scenario_by_
    # risk_model_id.get() lookup below only matches this assessment's own
    # selected risk models -- but that's relying on RiskModel ids never
    # colliding across versions, not on an explicit guarantee.)
    defaults = (
        db.query(CascadeRuleDefault)
        .filter(CascadeRuleDefault.knowledge_base_version_id == assessment.knowledge_base_version_id)
        .order_by(CascadeRuleDefault.sequence_number)
        .all()
    )
    for d in defaults:
        trigger_scenario = scenario_by_risk_model_id.get(d.trigger_risk_model_id)
        affected_scenario = scenario_by_risk_model_id.get(d.affected_risk_model_id)
        if trigger_scenario is None or affected_scenario is None:
            continue  # one or both scenarios not selected for this assessment
        if d.default_uplift_min != d.default_uplift_max:
            raise CalibrationError(
                f"CascadeRuleDefault {d.id} has a non-point uplift range "
                f"({d.default_uplift_min} != {d.default_uplift_max}) -- calibration only supports "
                "the point-anchor convention established in QUAN-10 seeding; no FairMappingRule "
                "adjusts cascade uplift."
            )
        db.add(CalibratedCascadeRule(
            id=uuid.uuid4(),
            assessment_id=assessment.id,
            trigger_scenario_id=trigger_scenario.id,
            affected_scenario_id=affected_scenario.id,
            uplift=float(d.default_uplift_min),
            sequence_number=d.sequence_number,
        ))


def _write_calibrated_correlations(
    db: Session, assessment: Assessment, scenario_by_risk_model_id: dict[uuid.UUID, CalibratedScenario]
) -> None:
    defaults = db.query(CorrelationDefault).filter(
        CorrelationDefault.knowledge_base_version_id == assessment.knowledge_base_version_id
    ).all()
    for d in defaults:
        scenario_a = scenario_by_risk_model_id.get(d.risk_model_a_id)
        scenario_b = scenario_by_risk_model_id.get(d.risk_model_b_id)
        if scenario_a is None or scenario_b is None:
            continue
        if d.default_coefficient_min != d.default_coefficient_max:
            raise CalibrationError(
                f"CorrelationDefault {d.id} has a non-point coefficient range "
                f"({d.default_coefficient_min} != {d.default_coefficient_max}) -- calibration only "
                "supports the point-anchor convention established in QUAN-10 seeding; no "
                "FairMappingRule adjusts correlation coefficients."
            )
        db.add(CalibratedCorrelation(
            id=uuid.uuid4(),
            assessment_id=assessment.id,
            scenario_a_id=scenario_a.id,
            scenario_b_id=scenario_b.id,
            coefficient=float(d.default_coefficient_min),
        ))
