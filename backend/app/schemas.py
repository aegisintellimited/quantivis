import uuid
from datetime import datetime
from typing import Literal

from pydantic import BaseModel, EmailStr, Field

from app.models import Role


# --- Auth ---

class UserRegister(BaseModel):
    email: EmailStr
    password: str = Field(min_length=8)
    full_name: str | None = None
    organisation_name: str = Field(min_length=1)


class UserLogin(BaseModel):
    email: EmailStr
    password: str


class Token(BaseModel):
    access_token: str
    token_type: str = "bearer"


class UserOut(BaseModel):
    id: uuid.UUID
    email: EmailStr
    full_name: str | None
    is_active: bool
    created_at: datetime

    model_config = {"from_attributes": True}


# --- Organisations ---

class OrganisationOut(BaseModel):
    id: uuid.UUID
    name: str
    industry: str | None
    country: str | None
    created_at: datetime

    model_config = {"from_attributes": True}


class MembershipOut(BaseModel):
    organisation: OrganisationOut
    role: Role

    model_config = {"from_attributes": True}


class MeOut(BaseModel):
    user: UserOut
    memberships: list[MembershipOut]


# --- Organisation invitations (QUAN-45) ---

class InvitationCreateIn(BaseModel):
    email: EmailStr
    role: Role


class InvitationOut(BaseModel):
    """token is the RAW invite token -- present only in the create
    response, exactly once. Never re-derivable afterward; only its
    SHA-256 hash is persisted."""
    id: uuid.UUID
    organisation_id: uuid.UUID
    email: EmailStr
    role: Role
    token: str
    expires_at: datetime


class InvitationAcceptIn(BaseModel):
    token: str


# --- Assessments (QUAN-37) ---

class AssessmentOut(BaseModel):
    """Minimal by design (QUAN-37): id + status only. Not a general
    Assessment representation -- that's future Assessment CRUD scope."""
    id: uuid.UUID
    status: str

    model_config = {"from_attributes": True}


# --- Assessment listing (QUAN-48) ---

class AssessmentSummaryOut(BaseModel):
    """Deliberately minimal, same discipline as AssessmentOut: id,
    status, created_at only -- enough for a list view (sorting,
    identifying which assessment is which), not a general Assessment
    representation. Does not reach into the Organisation-Profile/
    Business-Impact columns on Assessment (QUAN-46/QUAN-47) -- nothing
    populates them yet."""
    id: uuid.UUID
    status: str
    created_at: datetime

    model_config = {"from_attributes": True}


# --- Assessment creation (QUAN-40) ---

class AssessmentCreateIn(BaseModel):
    """Deliberately just organisation_id -- no risk-model selection input.
    See app/routers/assessments.py's create_assessment for why (the MVP
    always selects every applicable risk model, per
    AssessmentRiskModelSelection's own docstring)."""
    organisation_id: uuid.UUID


# --- Review Gate (QUAN-14, backend slice) ---

class ReviewDecisionIn(BaseModel):
    status: Literal["approved", "rejected"]
    notes: str | None = None


# --- Control Maturity Questionnaire (QUAN-12) ---

class ControlResponseIn(BaseModel):
    control_code: str
    maturity_level: Literal["not_implemented", "basic", "intermediate", "advanced"]


class ControlResponsesIn(BaseModel):
    responses: list[ControlResponseIn]
