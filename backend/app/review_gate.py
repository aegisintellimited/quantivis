"""
QUAN-14: the Review Gate (backend slice only -- no UI, per the ticket).

Plain backend business logic, mirroring calibration_engine.py's own
separation from the HTTP layer: this module owns the state-transition
rules, app/routers/assessments.py just calls into it.

Assessment.status today only has two real values in use anywhere in this
codebase ("draft", "calibrated") -- "in_review"/"approved"/"simulated"
exist only as a comment in the model, no code sets or checks them.
submit_review is what makes "approved" real for the first time.
"rejected" is deliberately never an Assessment.status value: it only
ever appears in CalibrationReview.status (which already has "pending |
approved | rejected" as its own documented vocabulary). A rejection
sends the assessment back to "draft" -- calibration_engine.py already
fully supports recalibrating a draft assessment, and the rejected
CalibrationReview row persists permanently regardless of what
Assessment.status does next, so no history is lost by reusing "draft"
rather than inventing a sixth Assessment state.

No "pending" CalibrationReview row is ever created -- a review only
exists once a decision has actually been made. That's a deliberate
simplification, not an oversight.
"""
from __future__ import annotations

import uuid

from sqlalchemy.orm import Session

from app.assessment_models import Assessment, CalibrationReview
from app.models import User

CALIBRATED_STATUS = "calibrated"
DRAFT_STATUS = "draft"
APPROVED_STATUS = "approved"

REVIEW_STATUS_APPROVED = "approved"
REVIEW_STATUS_REJECTED = "rejected"


class ReviewGateError(Exception):
    """Base class for all review_gate errors."""


class AssessmentNotReadyForReviewError(ReviewGateError):
    """Raised when a review is submitted against an assessment that isn't
    currently in "calibrated" status (not yet calibrated, or already
    reviewed)."""


def submit_review(db: Session, assessment: Assessment, reviewer: User, status: str, notes: str | None) -> CalibrationReview:
    if assessment.status != CALIBRATED_STATUS:
        raise AssessmentNotReadyForReviewError(
            f"Assessment {assessment.id} has status {assessment.status!r}, not {CALIBRATED_STATUS!r} -- "
            "a review can only be submitted against a calibrated assessment."
        )

    review = CalibrationReview(
        id=uuid.uuid4(),
        assessment_id=assessment.id,
        reviewed_by=reviewer.id,
        status=status,
        notes=notes,
    )
    db.add(review)

    if status == REVIEW_STATUS_APPROVED:
        assessment.status = APPROVED_STATUS
    elif status == REVIEW_STATUS_REJECTED:
        assessment.status = DRAFT_STATUS
    else:
        raise ReviewGateError(f"Unknown review status {status!r} -- expected 'approved' or 'rejected'.")

    db.commit()
    return review
