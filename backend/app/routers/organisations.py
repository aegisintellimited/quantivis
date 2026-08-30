import uuid

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session

from app.database import get_db
from app.deps import get_current_user
from app.invitations import (
    AlreadyMemberError,
    InvalidInvitationTokenError,
    InvitationEmailMismatchError,
    UnknownEmailError,
    accept_invitation,
    create_invitation,
)
from app.models import Organisation, Role, User
from app.schemas import InvitationAcceptIn, InvitationCreateIn, InvitationOut, MembershipOut

router = APIRouter(prefix="/api/organisations", tags=["organisations"])


@router.get("", response_model=list[MembershipOut])
def list_my_organisations(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    """
    Returns every organisation the current user belongs to, with their role
    in each. The frontend uses this to populate the organisation switcher.
    """
    return user.memberships


@router.post("/{organisation_id}/invitations", response_model=InvitationOut)
def create_organisation_invitation(
    organisation_id: uuid.UUID,
    payload: InvitationCreateIn,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """QUAN-45: ADMINISTRATOR-only. Returns the raw invite token exactly
    once, in this response -- share it out-of-band (no email-sending
    infrastructure exists in this project); only its hash is ever
    persisted, so it cannot be retrieved again after this call."""
    organisation = db.get(Organisation, organisation_id)
    if organisation is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Organisation not found.")
    membership = next((m for m in user.memberships if m.organisation_id == organisation_id), None)
    if membership is None or membership.role != Role.ADMINISTRATOR:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="You do not have permission to perform this action.")

    try:
        invitation, raw_token = create_invitation(db, organisation, invited_by=user, email=payload.email, role=payload.role)
    except (UnknownEmailError, AlreadyMemberError) as exc:
        raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_ENTITY, detail=str(exc)) from exc

    return InvitationOut(
        id=invitation.id,
        organisation_id=invitation.organisation_id,
        email=invitation.email,
        role=invitation.role,
        token=raw_token,
        expires_at=invitation.expires_at,
    )


@router.post("/invitations/accept", response_model=MembershipOut)
def accept_organisation_invitation(
    payload: InvitationAcceptIn,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """QUAN-45: the invited person, already authenticated as themselves,
    consumes the raw token they were given out-of-band. This is the
    real consent step -- creating an invitation never touches
    organisation_memberships by itself, only this does."""
    try:
        membership = accept_invitation(db, accepting_user=user, raw_token=payload.token)
    except InvalidInvitationTokenError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)) from exc
    except InvitationEmailMismatchError as exc:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail=str(exc)) from exc
    except AlreadyMemberError as exc:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail=str(exc)) from exc

    db.refresh(membership, attribute_names=["organisation"])
    return membership
