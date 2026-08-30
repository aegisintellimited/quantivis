"""
QUAN-45: the invite/accept flow that lets a second real user join an
existing organisation -- /register's own comment already anticipated
this ("subsequent members are invited via a future endpoint (out of M1
scope)"). Not a bare "add member" endpoint: creating an invitation
never touches organisation_memberships by itself; only a real accept
step, performed by the invited person while authenticated as
themselves, does.

Module boundary, matching calibration_engine.py/review_gate.py/
questionnaire.py's own established split: this module owns the
create/accept business logic; app/routers/organisations.py owns HTTP
routing, auth, and response handling.

v1 scope, per the approved investigation: only an already-registered
user can be invited (no combined register+join flow -- that's a
materially bigger, separate piece of scope); no email-sending
infrastructure (the raw token is returned once, in the create
response, for the inviter to share out-of-band); cross-organisation
membership is allowed (OrganisationMembership's own docstring already
says a user may belong to more than one organisation).
"""
from __future__ import annotations

import hashlib
import secrets
import uuid
from datetime import datetime, timedelta, timezone

from sqlalchemy.orm import Session

from app.models import Organisation, OrganisationInvitation, OrganisationMembership, Role, User

INVITATION_EXPIRY = timedelta(days=7)


class InvitationError(Exception):
    """Base class for all invitation errors."""


class UnknownEmailError(InvitationError):
    """Raised when the invited email doesn't belong to any registered
    user -- v1 only supports inviting an already-registered user."""


class AlreadyMemberError(InvitationError):
    """Raised when the target user is already a member of the target
    organisation -- checked both at invitation-creation time (fail
    fast, clear message) and again at accept time (the real guard,
    since membership state can change between the two)."""


class InvalidInvitationTokenError(InvitationError):
    """Raised when the presented token doesn't match any real,
    unexpired, not-yet-accepted invitation. Deliberately one generic
    message covering all three reasons (not found / expired / already
    used) -- distinguishing them to the caller would let an attacker
    enumerate which raw tokens are real."""


class InvitationEmailMismatchError(InvitationError):
    """Raised when the authenticated accepting user's email doesn't
    match the invitation's target email -- the actual consent/identity
    check this flow exists to enforce, per QUAN-45's own stated
    security concern (never a bare add-by-id endpoint)."""


def create_invitation(
    db: Session, organisation: Organisation, invited_by: User, email: str, role: Role
) -> tuple[OrganisationInvitation, str]:
    """Creates a real invitation. Returns (the persisted row, the RAW
    token) -- the raw token exists only in memory here and in this
    return value; only its SHA-256 hash is ever persisted, and this is
    the one and only time the raw value is available. Raises without
    any write if the email isn't a real registered user, or if that
    user is already a member of this organisation."""
    invited_user = db.query(User).filter(User.email == email).first()
    if invited_user is None:
        raise UnknownEmailError(
            f"No registered user with email {email!r} exists yet -- this invite flow only supports "
            "inviting an already-registered user."
        )

    already_member = (
        db.query(OrganisationMembership)
        .filter(
            OrganisationMembership.user_id == invited_user.id,
            OrganisationMembership.organisation_id == organisation.id,
        )
        .first()
    )
    if already_member is not None:
        raise AlreadyMemberError(f"{email} is already a member of this organisation.")

    raw_token = secrets.token_urlsafe(32)
    token_hash = hashlib.sha256(raw_token.encode("utf-8")).hexdigest()
    now = datetime.now(timezone.utc)

    invitation = OrganisationInvitation(
        id=uuid.uuid4(),
        organisation_id=organisation.id,
        email=email,
        role=role,
        token_hash=token_hash,
        invited_by=invited_by.id,
        created_at=now,
        expires_at=now + INVITATION_EXPIRY,
    )
    db.add(invitation)
    db.commit()
    db.refresh(invitation)

    return invitation, raw_token


def accept_invitation(db: Session, accepting_user: User, raw_token: str) -> OrganisationMembership:
    """Validates and consumes an invitation, creating the real
    OrganisationMembership. Raises without any write if the token is
    invalid/expired/already used, if the accepting user's authenticated
    email doesn't match the invitation's target email, or if they're
    already a member of the target organisation. The real
    uq_organisation_memberships_user_org constraint (migration 0007) is
    a last-line backstop behind the explicit check here, not a
    replacement for it -- this check exists to fail with a clear,
    named error, not a raw IntegrityError.
    """
    token_hash = hashlib.sha256(raw_token.encode("utf-8")).hexdigest()
    invitation = db.query(OrganisationInvitation).filter(OrganisationInvitation.token_hash == token_hash).first()

    now = datetime.now(timezone.utc)
    if invitation is None or invitation.accepted_at is not None or invitation.expires_at < now:
        raise InvalidInvitationTokenError("This invitation is invalid, expired, or has already been used.")

    if accepting_user.email.lower() != invitation.email.lower():
        raise InvitationEmailMismatchError(
            "This invitation was sent to a different email address than the one you're logged in with."
        )

    already_member = (
        db.query(OrganisationMembership)
        .filter(
            OrganisationMembership.user_id == accepting_user.id,
            OrganisationMembership.organisation_id == invitation.organisation_id,
        )
        .first()
    )
    if already_member is not None:
        raise AlreadyMemberError("You are already a member of this organisation.")

    try:
        membership = OrganisationMembership(
            id=uuid.uuid4(),
            user_id=accepting_user.id,
            organisation_id=invitation.organisation_id,
            role=invitation.role,
        )
        db.add(membership)
        invitation.accepted_at = now
        invitation.accepted_by = accepting_user.id
        db.commit()
    except Exception:
        db.rollback()
        raise

    db.refresh(membership)
    return membership
