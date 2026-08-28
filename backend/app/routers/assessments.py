"""
Assessment endpoints (QUAN-37).

Narrow scope, per the ticket: the calibration endpoint itself, plus the
minimal GET needed to verify its effect via the API without full
Assessment CRUD (which doesn't exist yet -- see the ticket for what
"testing this end-to-end as a human" would additionally require).

Authorization: organisation-membership-only (any member of the
assessment's owning organisation), no role restriction. There is no
role-checking dependency in app/deps.py yet -- see QUAN-38, logged
rather than built ad-hoc here.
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
from app.database import get_db
from app.deps import get_current_user
from app.models import User
from app.schemas import AssessmentOut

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
