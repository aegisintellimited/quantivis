"""
Assessment endpoints (QUAN-37 calibration, QUAN-14 review-submission
backend slice, QUAN-39 calibration detail read).

Narrow scope: the calibration endpoint, the minimal GET needed to
verify its effect via the API without full Assessment CRUD (which
doesn't exist yet), review-decision submission, and the calibration
detail read. Not in scope: any Review Gate UI.

Authorization: organisation-membership-only (any member of the
assessment's owning organisation) for every endpoint here, no role
restriction. There is no role-checking dependency in app/deps.py yet --
see QUAN-38, logged rather than built ad-hoc here. Reviewing/approving
is arguably more role-sensitive than triggering calibration, but that's
exactly why a one-off check here would be the wrong fix -- see QUAN-38.
"""
import logging
import uuid

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session

from app.assessment_models import Assessment
from app.calibration_engine import (
    AssessmentNotDraftError,
    CalibrationError,
    calibrate_assessment,
)
from app.calibration_reader import (
    AssessmentCalibrationOut,
    CalibrationReadError,
    NoCalibrationExistsError,
    get_assessment_calibration,
)
from app.database import get_db
from app.deps import get_current_user
from app.models import User
from app.review_gate import AssessmentNotReadyForReviewError, submit_review
from app.schemas import AssessmentOut, ReviewDecisionIn

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/api/assessments", tags=["assessments"])


def _load_assessment_for_user(assessment_id: uuid.UUID, user: User, db: Session) -> Assessment:
    assessment = db.get(Assessment, assessment_id)
    if assessment is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Assessment not found.")
    if not any(m.organisation_id == assessment.organisation_id for m in user.memberships):
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Not a member of this assessment's organisation.")
    return assessment


@router.get("/{assessment_id}", response_model=AssessmentOut)
def read_assessment(
    assessment_id: uuid.UUID,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    return _load_assessment_for_user(assessment_id, user, db)


@router.post("/{assessment_id}/calibrate", response_model=AssessmentOut)
def calibrate(
    assessment_id: uuid.UUID,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    assessment = _load_assessment_for_user(assessment_id, user, db)

    try:
        calibrate_assessment(db, assessment)
    except AssessmentNotDraftError as exc:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail=str(exc)) from exc
    except CalibrationError as exc:
        # MissingBaselineError, InvalidMaturityLevelError, and any other
        # CalibrationError all reflect a Knowledge Base / stored-data
        # problem, not something this request or its caller caused or can
        # fix by retrying -- full detail logged server-side only, generic
        # message returned to the client so no internal exception text
        # (table/column names, ids) reaches the API surface.
        logger.exception("Calibration failed for assessment %s", assessment_id)
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Calibration failed due to a Knowledge Base configuration issue.",
        ) from exc

    return assessment


@router.post("/{assessment_id}/reviews", response_model=AssessmentOut)
def submit_assessment_review(
    assessment_id: uuid.UUID,
    payload: ReviewDecisionIn,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    assessment = _load_assessment_for_user(assessment_id, user, db)

    try:
        submit_review(db, assessment, reviewer=user, status=payload.status, notes=payload.notes)
    except AssessmentNotReadyForReviewError as exc:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail=str(exc)) from exc

    return assessment


@router.get("/{assessment_id}/calibration", response_model=AssessmentCalibrationOut)
def read_assessment_calibration(
    assessment_id: uuid.UUID,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    assessment = _load_assessment_for_user(assessment_id, user, db)

    try:
        return get_assessment_calibration(db, assessment)
    except NoCalibrationExistsError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)) from exc
    except CalibrationReadError as exc:
        # InconsistentCalibrationStateError and any other CalibrationReadError
        # reflect a data-integrity problem, not something this request or its
        # caller caused or can fix by retrying -- full detail logged
        # server-side only, generic message to the client, same pattern as
        # the calibrate endpoint's own CalibrationError handling.
        logger.exception("Calibration read failed for assessment %s", assessment_id)
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Calibration data is inconsistent for this assessment.",
        ) from exc
