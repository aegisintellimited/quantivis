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


# --- Assessments (QUAN-37) ---

class AssessmentOut(BaseModel):
    """Minimal by design (QUAN-37): id + status only. Not a general
    Assessment representation -- that's future Assessment CRUD scope."""
    id: uuid.UUID
    status: str

    model_config = {"from_attributes": True}


# --- Review Gate (QUAN-14, backend slice) ---

class ReviewDecisionIn(BaseModel):
    status: Literal["approved", "rejected"]
    notes: str | None = None
