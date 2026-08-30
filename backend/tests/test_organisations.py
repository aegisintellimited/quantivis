"""
Tests for app.routers.organisations (QUAN-45): the invite/accept flow.

TestClient-based, matching test_assessments.py's exact pattern -- real
JWTs, the real outer-transaction/savepoint-wrapped Postgres session via
get_db override, no mocked dependency.
"""
from __future__ import annotations

import uuid

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import event
from sqlalchemy.orm import Session

from app.database import engine, get_db
from app.main import app
from app.models import Organisation, OrganisationInvitation, OrganisationMembership, Role, User
from app.security import create_access_token, hash_password


@pytest.fixture()
def db():
    """Same outer-transaction/savepoint pattern as test_assessments.py's
    `db` fixture -- always rolled back at teardown."""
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
def client(db):
    def override_get_db():
        yield db

    app.dependency_overrides[get_db] = override_get_db
    yield TestClient(app)
    app.dependency_overrides.clear()


def _make_org_and_user(db, org_name, role=Role.ADMINISTRATOR):
    org = Organisation(id=uuid.uuid4(), name=org_name)
    user = User(
        id=uuid.uuid4(), email=f"quan45-{uuid.uuid4()}@example.com",
        hashed_password=hash_password("irrelevant-not-testing-login"), full_name="QUAN-45 Test User",
    )
    db.add(org)
    db.add(user)
    db.commit()
    db.add(OrganisationMembership(id=uuid.uuid4(), user_id=user.id, organisation_id=org.id, role=role))
    db.commit()
    return org, user


def _make_registered_user(db, label):
    """A user with no organisation membership at all -- a real candidate
    to be invited into someone else's organisation."""
    user = User(
        id=uuid.uuid4(), email=f"quan45-{label}-{uuid.uuid4()}@example.com",
        hashed_password=hash_password("irrelevant-not-testing-login"), full_name="QUAN-45 Invitee",
    )
    db.add(user)
    db.commit()
    return user


def _auth_headers(user):
    return {"Authorization": f"Bearer {create_access_token(subject=str(user.id))}"}


# --- POST /api/organisations/{id}/invitations -------------------------------

def test_create_invitation_administrator_succeeds(client, db):
    org, admin = _make_org_and_user(db, "QUAN-45 test org (create succeeds)", role=Role.ADMINISTRATOR)
    invitee = _make_registered_user(db, "create-succeeds")

    resp = client.post(
        f"/api/organisations/{org.id}/invitations",
        json={"email": invitee.email, "role": "risk_analyst"},
        headers=_auth_headers(admin),
    )
    assert resp.status_code == 200, resp.text
    body = resp.json()
    assert body["organisation_id"] == str(org.id)
    assert body["email"] == invitee.email
    assert body["role"] == "risk_analyst"
    assert body["token"]  # a real raw token, present exactly here

    row = db.query(OrganisationInvitation).filter_by(organisation_id=org.id, email=invitee.email).one()
    assert row.role == Role.RISK_ANALYST
    assert row.accepted_at is None
    # only the hash is ever persisted -- the raw token is never stored verbatim
    assert row.token_hash != body["token"]


@pytest.mark.parametrize("role", [Role.RISK_ANALYST, Role.CISO, Role.EXECUTIVE])
def test_create_invitation_non_administrator_forbidden_no_side_effects(client, db, role):
    org, non_admin = _make_org_and_user(db, f"QUAN-45 test org (create forbidden {role.value})", role=role)
    invitee = _make_registered_user(db, f"cf-{role.value}")

    resp = client.post(
        f"/api/organisations/{org.id}/invitations",
        json={"email": invitee.email, "role": "risk_analyst"},
        headers=_auth_headers(non_admin),
    )
    assert resp.status_code == 403, resp.text
    assert resp.json() == {"detail": "You do not have permission to perform this action."}
    assert db.query(OrganisationInvitation).filter_by(organisation_id=org.id).count() == 0


def test_create_invitation_unknown_email_returns_422_no_side_effects(client, db):
    org, admin = _make_org_and_user(db, "QUAN-45 test org (unknown email)")

    resp = client.post(
        f"/api/organisations/{org.id}/invitations",
        json={"email": "nobody-real@example.com", "role": "risk_analyst"},
        headers=_auth_headers(admin),
    )
    assert resp.status_code == 422, resp.text
    assert db.query(OrganisationInvitation).count() == 0


def test_create_invitation_already_member_returns_422_no_side_effects(client, db):
    org, admin = _make_org_and_user(db, "QUAN-45 test org (already member)")
    _org2, already_member_user = _make_org_and_user(db, "QUAN-45 test org (already member's own org)")
    db.add(OrganisationMembership(id=uuid.uuid4(), user_id=already_member_user.id, organisation_id=org.id, role=Role.RISK_ANALYST))
    db.commit()

    resp = client.post(
        f"/api/organisations/{org.id}/invitations",
        json={"email": already_member_user.email, "role": "ciso"},
        headers=_auth_headers(admin),
    )
    assert resp.status_code == 422, resp.text
    assert db.query(OrganisationInvitation).filter_by(organisation_id=org.id).count() == 0


def test_create_invitation_org_not_found(client, db):
    _org, admin = _make_org_and_user(db, "QUAN-45 test org (404 caller)")
    resp = client.post(
        f"/api/organisations/{uuid.uuid4()}/invitations",
        json={"email": "someone@example.com", "role": "risk_analyst"},
        headers=_auth_headers(admin),
    )
    assert resp.status_code == 404


# --- POST /api/organisations/invitations/accept ------------------------------

def test_accept_invitation_succeeds_creates_real_membership_with_correct_role(client, db):
    org, admin = _make_org_and_user(db, "QUAN-45 test org (accept succeeds)")
    invitee = _make_registered_user(db, "accept-succeeds")

    create_resp = client.post(
        f"/api/organisations/{org.id}/invitations",
        json={"email": invitee.email, "role": "executive"},
        headers=_auth_headers(admin),
    )
    token = create_resp.json()["token"]

    accept_resp = client.post(
        "/api/organisations/invitations/accept",
        json={"token": token},
        headers=_auth_headers(invitee),
    )
    assert accept_resp.status_code == 200, accept_resp.text
    body = accept_resp.json()
    assert body["role"] == "executive"
    assert body["organisation"]["id"] == str(org.id)

    membership = db.query(OrganisationMembership).filter_by(user_id=invitee.id, organisation_id=org.id).one()
    assert membership.role == Role.EXECUTIVE

    invitation = db.query(OrganisationInvitation).filter_by(organisation_id=org.id, email=invitee.email).one()
    assert invitation.accepted_at is not None
    assert invitation.accepted_by == invitee.id


def test_accept_invitation_wrong_email_forbidden_no_side_effects(client, db):
    """The actual consent/identity check this whole flow exists to
    enforce -- a real, different, authenticated user must not be able
    to consume someone else's invitation."""
    org, admin = _make_org_and_user(db, "QUAN-45 test org (wrong email)")
    invitee = _make_registered_user(db, "wrong-intended")
    wrong_user = _make_registered_user(db, "wrong-email-actual")

    create_resp = client.post(
        f"/api/organisations/{org.id}/invitations",
        json={"email": invitee.email, "role": "risk_analyst"},
        headers=_auth_headers(admin),
    )
    token = create_resp.json()["token"]

    accept_resp = client.post(
        "/api/organisations/invitations/accept",
        json={"token": token},
        headers=_auth_headers(wrong_user),
    )
    assert accept_resp.status_code == 403, accept_resp.text
    assert db.query(OrganisationMembership).filter_by(user_id=wrong_user.id, organisation_id=org.id).count() == 0

    invitation = db.query(OrganisationInvitation).filter_by(organisation_id=org.id, email=invitee.email).one()
    assert invitation.accepted_at is None


def test_accept_invitation_invalid_token_returns_404(client, db):
    _org, user = _make_org_and_user(db, "QUAN-45 test org (invalid token caller)")
    resp = client.post(
        "/api/organisations/invitations/accept",
        json={"token": "not-a-real-token"},
        headers=_auth_headers(user),
    )
    assert resp.status_code == 404


def test_accept_invitation_already_used_returns_404_no_side_effects(client, db):
    org, admin = _make_org_and_user(db, "QUAN-45 test org (already used)")
    invitee = _make_registered_user(db, "already-used")

    create_resp = client.post(
        f"/api/organisations/{org.id}/invitations",
        json={"email": invitee.email, "role": "risk_analyst"},
        headers=_auth_headers(admin),
    )
    token = create_resp.json()["token"]

    first = client.post("/api/organisations/invitations/accept", json={"token": token}, headers=_auth_headers(invitee))
    assert first.status_code == 200

    second = client.post("/api/organisations/invitations/accept", json={"token": token}, headers=_auth_headers(invitee))
    assert second.status_code == 404, second.text

    # Only ever one real membership row, not two.
    assert db.query(OrganisationMembership).filter_by(user_id=invitee.id, organisation_id=org.id).count() == 1


def test_accept_invitation_already_member_returns_409(client, db):
    """The accept-time guard specifically, distinct from create-time:
    two real invitations for the same email/org, the first accepted
    (making the user a real member), then the second -- still a valid,
    unexpired, unused token -- correctly rejected."""
    org, admin = _make_org_and_user(db, "QUAN-45 test org (accept already member)")
    invitee = _make_registered_user(db, "acc-already")

    first_create = client.post(
        f"/api/organisations/{org.id}/invitations",
        json={"email": invitee.email, "role": "risk_analyst"},
        headers=_auth_headers(admin),
    )
    first_token = first_create.json()["token"]

    second_create = client.post(
        f"/api/organisations/{org.id}/invitations",
        json={"email": invitee.email, "role": "ciso"},
        headers=_auth_headers(admin),
    )
    second_token = second_create.json()["token"]

    first_accept = client.post(
        "/api/organisations/invitations/accept", json={"token": first_token}, headers=_auth_headers(invitee)
    )
    assert first_accept.status_code == 200, first_accept.text

    second_accept = client.post(
        "/api/organisations/invitations/accept", json={"token": second_token}, headers=_auth_headers(invitee)
    )
    assert second_accept.status_code == 409, second_accept.text

    # Still just the one real membership, with the FIRST invitation's role.
    membership = db.query(OrganisationMembership).filter_by(user_id=invitee.id, organisation_id=org.id).one()
    assert membership.role == Role.RISK_ANALYST


def test_invite_and_accept_allows_cross_organisation_membership(client, db):
    """QUAN-45 decision: a user already a member of a DIFFERENT
    organisation can still be invited into and join this one --
    OrganisationMembership's own docstring already says a user may
    belong to more than one organisation."""
    org_a, _admin_a = _make_org_and_user(db, "QUAN-45 test org A (cross-org)")
    org_b, admin_b = _make_org_and_user(db, "QUAN-45 test org B (cross-org)")

    # invitee is already a member of org_a via _make_org_and_user's own pattern
    invitee = _make_registered_user(db, "cross-org")
    db.add(OrganisationMembership(id=uuid.uuid4(), user_id=invitee.id, organisation_id=org_a.id, role=Role.RISK_ANALYST))
    db.commit()

    create_resp = client.post(
        f"/api/organisations/{org_b.id}/invitations",
        json={"email": invitee.email, "role": "ciso"},
        headers=_auth_headers(admin_b),
    )
    assert create_resp.status_code == 200, create_resp.text

    accept_resp = client.post(
        "/api/organisations/invitations/accept",
        json={"token": create_resp.json()["token"]},
        headers=_auth_headers(invitee),
    )
    assert accept_resp.status_code == 200, accept_resp.text

    memberships = db.query(OrganisationMembership).filter_by(user_id=invitee.id).all()
    assert {m.organisation_id for m in memberships} == {org_a.id, org_b.id}
