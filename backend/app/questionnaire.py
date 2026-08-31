"""
QUAN-12: the Control Maturity Questionnaire -- lists the real KB-level
Control rows for an assessment's pinned knowledge_base_version_id and
persists AssessmentControlResponse rows against it.

Module boundary, matching calibration_engine.py/calibration_reader.py
and simulation_engine.py/simulation_reader.py's own established split:
this module owns the read (list_assessment_controls) and write
(submit_control_responses) logic; app/routers/assessments.py owns HTTP
routing, auth, and response handling.

Does not call calibration_engine.calibrate_assessment and does not
decide anything about calibration itself -- calibrate_assessment
already handles a partially- or fully-unanswered questionnaire
gracefully (every unanswered control defaults to not_implemented/
defaulted), by design, unchanged here.
"""
from __future__ import annotations

import uuid

from pydantic import BaseModel
from sqlalchemy.orm import Session

from app.assessment_models import Assessment, AssessmentControlResponse
from app.knowledge_models import Control, FairMappingRule
from app.schemas import ControlResponsesIn

DRAFT_STATUS = "draft"

# QUAN-12-guidance: canonical tier display order, matching the frontend's
# own MATURITY_OPTIONS order (AssessmentQuestionnaire.tsx) -- not DB
# insertion order, which is not guaranteed to match this.
MATURITY_LEVELS = ("not_implemented", "basic", "intermediate", "advanced")


class QuestionnaireError(Exception):
    """Base class for all questionnaire errors."""


class AssessmentNotDraftError(QuestionnaireError):
    """Raised when control responses are submitted against a non-draft
    assessment. Mirrors calibration_engine.py's own
    AssessmentNotDraftError in name and reasoning -- deliberately a
    separate class, not a shared import, matching this project's
    one-error-hierarchy-per-module precedent (SimulationEngineError,
    CalibrationReadError, etc. each define their own)."""


class DuplicateControlCodeError(QuestionnaireError):
    """Raised when the same control_code appears more than once in a
    single submission."""


class UnknownControlCodeError(QuestionnaireError):
    """Raised when a submitted control_code isn't a real Control for
    this assessment's pinned knowledge_base_version_id."""


class MaturityTierOut(BaseModel):
    """QUAN-12-guidance: one maturity tier's questionnaire guidance text
    for a control -- level plus the short, reviewer-facing description
    of what distinguishes it (FairMappingRule.tier_description). NOT the
    same content as FairMappingRule.rationale, which is the technical/
    citation register for a calibration reviewer, not this audience."""
    level: str
    description: str


class ControlOut(BaseModel):
    code: str
    name: str
    description: str | None
    category: str | None
    current_maturity_level: str | None
    tiers: list[MaturityTierOut]


def list_assessment_controls(db: Session, assessment: Assessment) -> list[ControlOut]:
    """Every real Control for this assessment's pinned KB version,
    ordered by code for a stable, deterministic display order (no
    sequence_number exists on Control -- this is a display-list
    ordering choice, not the QUAN-5 numerical-contract ordering, which
    has nothing to do with this module). current_maturity_level is the
    already-persisted answer, if any, so the questionnaire can pre-fill
    on load -- supporting partial/incremental submission (QUAN-12
    decision: partial submission allowed).

    QUAN-12-guidance: `tiers` carries the questionnaire's maturity-level
    guidance text, sourced from FairMappingRule.tier_description for
    this same KB version -- the real, versioned, calibration-content
    home for this text (see migration 0008), not a live read of
    docs/fair_mapping_rules_final_v2.md. Ordered by MATURITY_LEVELS, not
    DB insertion order.
    """
    controls = (
        db.query(Control)
        .filter(Control.knowledge_base_version_id == assessment.knowledge_base_version_id)
        .order_by(Control.code)
        .all()
    )
    current_by_code = {
        r.control_code: r.maturity_level
        for r in db.query(AssessmentControlResponse).filter(AssessmentControlResponse.assessment_id == assessment.id)
    }
    tier_descriptions_by_control: dict[str, dict[str, str]] = {}
    for rule in db.query(FairMappingRule).filter(
        FairMappingRule.knowledge_base_version_id == assessment.knowledge_base_version_id
    ):
        tier_descriptions_by_control.setdefault(rule.control_code, {})[rule.maturity_level] = rule.tier_description

    return [
        ControlOut(
            code=c.code,
            name=c.name,
            description=c.description,
            category=c.category,
            current_maturity_level=current_by_code.get(c.code),
            tiers=[
                MaturityTierOut(level=level, description=description)
                for level in MATURITY_LEVELS
                if (description := tier_descriptions_by_control.get(c.code, {}).get(level)) is not None
            ],
        )
        for c in controls
    ]


def submit_control_responses(
    db: Session, assessment: Assessment, payload: ControlResponsesIn
) -> list[ControlOut]:
    """Per-control upsert, not a wholesale delete-and-replace of every
    AssessmentControlResponse row for the assessment: only the
    control_codes present in this submission are touched (deleted then
    re-inserted, so no duplicate row for any resubmitted control can
    ever exist) -- previously-answered controls not included in this
    request are left completely untouched. A wholesale replace would
    silently erase prior answers on a partial/incremental resubmission,
    which QUAN-12's own decision to allow partial submission explicitly
    rules out.

    Raises without any write if the assessment isn't draft, or if the
    submission is internally invalid (duplicate or unknown
    control_code) -- same "validate before writing" contract as
    calibration_engine.calibrate_assessment.
    """
    if assessment.status != DRAFT_STATUS:
        raise AssessmentNotDraftError(
            f"Assessment {assessment.id} has status {assessment.status!r}, not {DRAFT_STATUS!r} -- "
            "control responses may only be submitted while the assessment is in draft."
        )

    submitted_codes = [r.control_code for r in payload.responses]
    if len(submitted_codes) != len(set(submitted_codes)):
        raise DuplicateControlCodeError(
            f"Assessment {assessment.id}: submission contains a duplicate control_code."
        )

    real_codes = {
        row[0]
        for row in db.query(Control.code).filter(
            Control.knowledge_base_version_id == assessment.knowledge_base_version_id
        )
    }
    unknown = [code for code in submitted_codes if code not in real_codes]
    if unknown:
        raise UnknownControlCodeError(
            f"Assessment {assessment.id}: unknown control_code(s) {unknown} for this assessment's "
            "knowledge base version."
        )

    try:
        if submitted_codes:
            db.query(AssessmentControlResponse).filter(
                AssessmentControlResponse.assessment_id == assessment.id,
                AssessmentControlResponse.control_code.in_(submitted_codes),
            ).delete(synchronize_session=False)
            for response in payload.responses:
                db.add(AssessmentControlResponse(
                    id=uuid.uuid4(),
                    assessment_id=assessment.id,
                    control_code=response.control_code,
                    maturity_level=response.maturity_level,
                ))
        db.commit()
    except Exception:
        db.rollback()
        raise

    return list_assessment_controls(db, assessment)
