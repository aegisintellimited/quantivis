"""
Tests for app.questionnaire (QUAN-12): list_assessment_controls and
submit_control_responses, direct-function-call style, real Postgres.
Same outer-transaction/savepoint db fixture as test_calibration_engine.py
-- see that file's docstring for the full rationale.

Real-HTTP endpoint tests (GET/PUT, auth, role gating, and the real
calibration-picks-up-explicit-answers proof closing QUAN-42) live in
test_assessments.py, matching this project's established split between
direct-function tests (this file) and real-HTTP tests (test_assessments.py).
"""
from __future__ import annotations

import uuid

import pytest
from sqlalchemy import event
from sqlalchemy.orm import Session

from app import questionnaire as q
from app.assessment_models import Assessment, AssessmentControlResponse
from app.database import engine
from app.knowledge_models import KnowledgeBaseVersion
from app.models import Organisation, User
from app.schemas import ControlResponseIn, ControlResponsesIn

REAL_KB_LABEL = "v1.0"
REAL_CONTROL_CODES = {
    "edr", "incident_response_plan", "mdr", "mfa", "offline_immutable_backups",
    "pam", "secure_email_gateway", "security_awareness_training", "siem", "waf",
}


@pytest.fixture()
def db():
    """Same outer-transaction/savepoint pattern as
    test_calibration_engine.py's `db` fixture -- always rolled back at
    teardown."""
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
    org = Organisation(id=uuid.uuid4(), name="QUAN-12 questionnaire test org")
    user = User(
        id=uuid.uuid4(),
        email=f"questionnaire-test-{uuid.uuid4()}@example.invalid",
        hashed_password="x",
        full_name="Questionnaire Test User",
    )
    db.add(org)
    db.add(user)
    db.commit()
    return org, user


def _real_kb_version_id(db):
    return db.query(KnowledgeBaseVersion.id).filter(KnowledgeBaseVersion.label == REAL_KB_LABEL).scalar()


def _make_assessment(db, org, user, kb_id, status="draft"):
    assessment = Assessment(
        id=uuid.uuid4(), organisation_id=org.id, knowledge_base_version_id=kb_id,
        status=status, created_by=user.id,
    )
    db.add(assessment)
    db.commit()
    db.refresh(assessment)
    return assessment


def _responses(pairs: dict[str, str]) -> ControlResponsesIn:
    return ControlResponsesIn(responses=[ControlResponseIn(control_code=k, maturity_level=v) for k, v in pairs.items()])


def test_list_assessment_controls_returns_all_10_real_controls(db, org_and_user):
    org, user = org_and_user
    kb_id = _real_kb_version_id(db)
    assessment = _make_assessment(db, org, user, kb_id)

    controls = q.list_assessment_controls(db, assessment)

    assert {c.code for c in controls} == REAL_CONTROL_CODES
    assert len(controls) == 10
    assert all(c.current_maturity_level is None for c in controls)
    assert all(c.name for c in controls)


def test_submit_control_responses_creates_correct_rows(db, org_and_user):
    org, user = org_and_user
    kb_id = _real_kb_version_id(db)
    assessment = _make_assessment(db, org, user, kb_id)

    result = q.submit_control_responses(db, assessment, _responses({"mfa": "basic", "siem": "advanced"}))

    by_code = {c.code: c.current_maturity_level for c in result}
    assert by_code["mfa"] == "basic"
    assert by_code["siem"] == "advanced"
    assert by_code["edr"] is None

    persisted = {
        r.control_code: r.maturity_level
        for r in db.query(AssessmentControlResponse).filter_by(assessment_id=assessment.id)
    }
    assert persisted == {"mfa": "basic", "siem": "advanced"}


def test_resubmission_of_same_control_replaces_not_duplicates(db, org_and_user):
    org, user = org_and_user
    kb_id = _real_kb_version_id(db)
    assessment = _make_assessment(db, org, user, kb_id)

    q.submit_control_responses(db, assessment, _responses({"mfa": "basic"}))
    q.submit_control_responses(db, assessment, _responses({"mfa": "advanced"}))

    rows = db.query(AssessmentControlResponse).filter_by(assessment_id=assessment.id, control_code="mfa").all()
    assert len(rows) == 1
    assert rows[0].maturity_level == "advanced"


def test_partial_resubmission_leaves_other_controls_untouched(db, org_and_user):
    org, user = org_and_user
    kb_id = _real_kb_version_id(db)
    assessment = _make_assessment(db, org, user, kb_id)

    q.submit_control_responses(db, assessment, _responses({"mfa": "basic", "siem": "intermediate"}))
    # Only resubmit mfa -- siem's earlier answer must survive untouched.
    q.submit_control_responses(db, assessment, _responses({"mfa": "advanced"}))

    persisted = {
        r.control_code: r.maturity_level
        for r in db.query(AssessmentControlResponse).filter_by(assessment_id=assessment.id)
    }
    assert persisted == {"mfa": "advanced", "siem": "intermediate"}


def test_submit_against_non_draft_raises_and_writes_nothing(db, org_and_user):
    org, user = org_and_user
    kb_id = _real_kb_version_id(db)
    assessment = _make_assessment(db, org, user, kb_id, status="calibrated")

    with pytest.raises(q.AssessmentNotDraftError, match="calibrated"):
        q.submit_control_responses(db, assessment, _responses({"mfa": "basic"}))

    assert db.query(AssessmentControlResponse).filter_by(assessment_id=assessment.id).count() == 0


def test_submit_duplicate_control_code_in_request_raises_and_writes_nothing(db, org_and_user):
    org, user = org_and_user
    kb_id = _real_kb_version_id(db)
    assessment = _make_assessment(db, org, user, kb_id)

    payload = ControlResponsesIn(responses=[
        ControlResponseIn(control_code="mfa", maturity_level="basic"),
        ControlResponseIn(control_code="mfa", maturity_level="advanced"),
    ])
    with pytest.raises(q.DuplicateControlCodeError):
        q.submit_control_responses(db, assessment, payload)

    assert db.query(AssessmentControlResponse).filter_by(assessment_id=assessment.id).count() == 0


def test_submit_unknown_control_code_raises_and_writes_nothing(db, org_and_user):
    org, user = org_and_user
    kb_id = _real_kb_version_id(db)
    assessment = _make_assessment(db, org, user, kb_id)

    with pytest.raises(q.UnknownControlCodeError):
        q.submit_control_responses(db, assessment, _responses({"not_a_real_control": "basic"}))

    assert db.query(AssessmentControlResponse).filter_by(assessment_id=assessment.id).count() == 0


def test_submit_empty_responses_is_a_noop(db, org_and_user):
    org, user = org_and_user
    kb_id = _real_kb_version_id(db)
    assessment = _make_assessment(db, org, user, kb_id)

    result = q.submit_control_responses(db, assessment, ControlResponsesIn(responses=[]))

    assert len(result) == 10
    assert all(c.current_maturity_level is None for c in result)
    assert db.query(AssessmentControlResponse).filter_by(assessment_id=assessment.id).count() == 0


def test_list_assessment_controls_returns_all_4_tiers_in_order_for_every_control(db, org_and_user):
    """QUAN-12-guidance: every one of the 10 real controls carries
    exactly 4 tiers, in the canonical not_implemented/basic/
    intermediate/advanced order -- not DB insertion order."""
    org, user = org_and_user
    kb_id = _real_kb_version_id(db)
    assessment = _make_assessment(db, org, user, kb_id)

    controls = q.list_assessment_controls(db, assessment)

    assert len(controls) == 10
    for control in controls:
        levels = [tier.level for tier in control.tiers]
        assert levels == ["not_implemented", "basic", "intermediate", "advanced"], control.code
        assert all(tier.description for tier in control.tiers), control.code


def test_list_assessment_controls_mfa_tier_descriptions_exact_wording(db, org_and_user):
    """QUAN-12-guidance: exact wording, not just presence -- matching
    this project's QUAN-14/QUAN-44 standard. Values approved verbatim
    in the QUAN-12-guidance migration-plan report (migration 0008)."""
    org, user = org_and_user
    kb_id = _real_kb_version_id(db)
    assessment = _make_assessment(db, org, user, kb_id)

    controls = q.list_assessment_controls(db, assessment)
    mfa = next(c for c in controls if c.code == "mfa")

    descriptions_by_level = {tier.level: tier.description for tier in mfa.tiers}
    assert descriptions_by_level == {
        "not_implemented": "No MFA in place.",
        "basic": "SMS/push-based MFA; legacy authentication protocols still allowed.",
        "intermediate": "Organisation-wide MFA, legacy protocols disabled, app-based authenticator.",
        "advanced": "FIDO2 hardware security keys or passkeys, no legacy fallback.",
    }


def test_list_assessment_controls_tier_descriptions_are_not_the_rationale_text(db, org_and_user):
    """Guards against the exact confusion this feature exists to avoid:
    tier_description (reviewer-facing) must never be the same string as
    rationale (the technical/citation register) -- see migration 0008's
    own docstring for why these are deliberately different content."""
    org, user = org_and_user
    kb_id = _real_kb_version_id(db)
    assessment = _make_assessment(db, org, user, kb_id)

    controls = q.list_assessment_controls(db, assessment)
    mfa_basic = next(t for t in next(c for c in controls if c.code == "mfa").tiers if t.level == "basic")

    assert "Google/NYU/UCSD" not in mfa_basic.description
    assert mfa_basic.description == "SMS/push-based MFA; legacy authentication protocols still allowed."
