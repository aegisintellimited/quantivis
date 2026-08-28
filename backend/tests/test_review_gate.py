"""
Tests for app.review_gate (QUAN-14 backend slice).

Same real-Postgres, outer-transaction/savepoint-wrapped pattern as
test_calibration_engine.py -- see that file's `db` fixture docstring for
the full rationale (real FK behaviour, no reliance on SQLite).
"""
from __future__ import annotations

import uuid

import pytest
from sqlalchemy import event
from sqlalchemy.orm import Session

from app import review_gate as rg
from app.assessment_models import Assessment, AssessmentRiskModelSelection, CalibrationReview
from app.database import engine
from app.knowledge_models import KnowledgeBaseVersion, RiskModel
from app.models import Organisation, User

REAL_KB_LABEL = "v1.0"


@pytest.fixture()
def db():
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
def org_and_user(db):
    org = Organisation(id=uuid.uuid4(), name="QUAN-14 review_gate test org")
    user = User(
        id=uuid.uuid4(), email=f"review-test-{uuid.uuid4()}@example.invalid",
        hashed_password="x", full_name="Review Gate Test User",
    )
    db.add(org)
    db.add(user)
    db.commit()
    return org, user


def _real_kb_version_id(db):
    return db.query(KnowledgeBaseVersion.id).filter(KnowledgeBaseVersion.label == REAL_KB_LABEL).scalar()


def _real_risk_model_id(db, code):
    return db.query(RiskModel.id).filter(RiskModel.code == code).scalar()


def _make_assessment(db, org, user, kb_version_id, risk_model_ids, status="draft"):
    assessment = Assessment(
        id=uuid.uuid4(), organisation_id=org.id, knowledge_base_version_id=kb_version_id,
        status=status, created_by=user.id,
    )
    db.add(assessment)
    for rm_id in risk_model_ids:
        db.add(AssessmentRiskModelSelection(id=uuid.uuid4(), assessment_id=assessment.id, risk_model_id=rm_id))
    db.commit()
    db.refresh(assessment)
    return assessment


def test_approve_creates_review_row_and_sets_approved(db, org_and_user):
    org, user = org_and_user
    kb_id = _real_kb_version_id(db)
    ddos_id = _real_risk_model_id(db, "ddos")
    assessment = _make_assessment(db, org, user, kb_id, [ddos_id], status="calibrated")

    review = rg.submit_review(db, assessment, reviewer=user, status="approved", notes="looks fine")

    assert review.id is not None
    assert review.assessment_id == assessment.id
    assert review.reviewed_by == user.id
    assert review.status == "approved"
    assert review.notes == "looks fine"

    db.refresh(assessment)
    assert assessment.status == "approved"

    persisted = db.query(CalibrationReview).filter_by(assessment_id=assessment.id).one()
    assert persisted.id == review.id
    assert persisted.status == "approved"


def test_reject_creates_review_row_and_sets_draft(db, org_and_user):
    org, user = org_and_user
    kb_id = _real_kb_version_id(db)
    ddos_id = _real_risk_model_id(db, "ddos")
    assessment = _make_assessment(db, org, user, kb_id, [ddos_id], status="calibrated")

    review = rg.submit_review(db, assessment, reviewer=user, status="rejected", notes="numbers look off")

    assert review.status == "rejected"

    db.refresh(assessment)
    assert assessment.status == "draft"  # sent back to draft, NOT a new "rejected" Assessment state

    persisted = db.query(CalibrationReview).filter_by(assessment_id=assessment.id).one()
    assert persisted.status == "rejected"  # the rejection itself is never lost, even though status reverted


def test_review_on_non_calibrated_assessment_raises_and_writes_nothing(db, org_and_user):
    org, user = org_and_user
    kb_id = _real_kb_version_id(db)
    ddos_id = _real_risk_model_id(db, "ddos")
    assessment = _make_assessment(db, org, user, kb_id, [ddos_id], status="draft")

    with pytest.raises(rg.AssessmentNotReadyForReviewError):
        rg.submit_review(db, assessment, reviewer=user, status="approved", notes=None)

    db.refresh(assessment)
    assert assessment.status == "draft"
    assert db.query(CalibrationReview).filter_by(assessment_id=assessment.id).count() == 0


def test_notes_optional(db, org_and_user):
    org, user = org_and_user
    kb_id = _real_kb_version_id(db)
    ddos_id = _real_risk_model_id(db, "ddos")
    assessment = _make_assessment(db, org, user, kb_id, [ddos_id], status="calibrated")

    review = rg.submit_review(db, assessment, reviewer=user, status="approved", notes=None)
    assert review.notes is None
