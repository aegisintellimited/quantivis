"""
Domain service for Security Investment management (QUAN-54).

Provides CRUD operations and business validation for granular security
investments associated with an Assessment. Supports both actual organisational
spend and reference/typical benchmark costs.
"""
from __future__ import annotations

import uuid
from datetime import datetime, timezone

from sqlalchemy.orm import Session

from app.assessment_models import Assessment
from app.investment_models import SecurityInvestment
from app.knowledge_models import Control
from app.models import User
from app.schemas import SecurityInvestmentCreateIn, SecurityInvestmentUpdateIn


class InvestmentError(Exception):
    """Base domain exception for investment operations."""


class InvestmentNotFoundError(InvestmentError):
    """Raised when a security investment cannot be found for an assessment."""


class InvalidControlCodeError(InvestmentError):
    """Raised when a specified control_code is not present in the assessment's Knowledge Base version."""


class InvalidInvestmentDataError(InvestmentError):
    """Raised when merged update data violates investment consistency rules."""


def list_investments(db: Session, assessment: Assessment) -> list[SecurityInvestment]:
    """
    Returns all security investments for the assessment, ordered by creation date descending.
    """
    return (
        db.query(SecurityInvestment)
        .filter(SecurityInvestment.assessment_id == assessment.id)
        .order_by(SecurityInvestment.created_at.desc())
        .all()
    )


def get_investment(db: Session, assessment: Assessment, investment_id: uuid.UUID) -> SecurityInvestment:
    """
    Retrieves a single security investment by ID, strictly scoped to the specified assessment.
    Raises InvestmentNotFoundError if not found.
    """
    investment = (
        db.query(SecurityInvestment)
        .filter(
            SecurityInvestment.id == investment_id,
            SecurityInvestment.assessment_id == assessment.id,
        )
        .first()
    )
    if investment is None:
        raise InvestmentNotFoundError(f"Security investment {investment_id} not found for this assessment.")
    return investment


def create_investment(
    db: Session,
    assessment: Assessment,
    user: User,
    payload: SecurityInvestmentCreateIn,
) -> SecurityInvestment:
    """
    Creates a new security investment associated with the assessment.
    Validates control_code against the assessment's pinned Knowledge Base version if provided.
    """
    if payload.control_code:
        control = (
            db.query(Control)
            .filter(
                Control.knowledge_base_version_id == assessment.knowledge_base_version_id,
                Control.code == payload.control_code,
            )
            .first()
        )
        if control is None:
            raise InvalidControlCodeError(
                f"Control code '{payload.control_code}' is not valid for Knowledge Base version {assessment.knowledge_base_version_id}."
            )

    investment = SecurityInvestment(
        id=uuid.uuid4(),
        assessment_id=assessment.id,
        name=payload.name,
        category=payload.category,
        cost_type=payload.cost_type,
        amount=payload.amount,
        currency=payload.currency,
        period_start=payload.period_start,
        period_end=payload.period_end,
        amortisation_years=payload.amortisation_years,
        control_code=payload.control_code,
        is_reference_cost=payload.is_reference_cost,
        notes=payload.notes,
        created_by=user.id,
    )
    db.add(investment)
    db.commit()
    db.refresh(investment)
    return investment


def update_investment(
    db: Session,
    assessment: Assessment,
    investment_id: uuid.UUID,
    payload: SecurityInvestmentUpdateIn,
) -> SecurityInvestment:
    """
    Updates an existing security investment.
    Merges updated fields with existing state and verifies that financial consistency
    invariants (e.g. OPEX periods, CAPEX amortisation) hold on the merged record.
    """
    investment = get_investment(db, assessment, investment_id)
    update_data = payload.model_dump(exclude_unset=True)

    if "control_code" in update_data:
        code_to_check = update_data["control_code"]
        if code_to_check:
            control = (
                db.query(Control)
                .filter(
                    Control.knowledge_base_version_id == assessment.knowledge_base_version_id,
                    Control.code == code_to_check,
                )
                .first()
            )
            if control is None:
                raise InvalidControlCodeError(
                    f"Control code '{code_to_check}' is not valid for Knowledge Base version {assessment.knowledge_base_version_id}."
                )

    # Compute candidate merged state to validate financial consistency
    candidate_cost_type = update_data.get("cost_type", investment.cost_type).upper()
    candidate_start = update_data.get("period_start", investment.period_start)
    candidate_end = update_data.get("period_end", investment.period_end)
    candidate_amort = update_data.get("amortisation_years", investment.amortisation_years)

    if candidate_cost_type == "OPEX":
        if candidate_end is None:
            raise InvalidInvestmentDataError("period_end is required for OPEX investments.")
        if candidate_end <= candidate_start:
            raise InvalidInvestmentDataError("period_end must be strictly after period_start for OPEX investments.")
        if "amortisation_years" in update_data and update_data["amortisation_years"] is not None:
            raise InvalidInvestmentDataError("amortisation_years must be null/omitted for OPEX investments.")
    elif candidate_cost_type == "CAPEX":
        if candidate_amort is None:
            raise InvalidInvestmentDataError("amortisation_years is required for CAPEX investments.")
        if candidate_amort < 1:
            raise InvalidInvestmentDataError("amortisation_years must be at least 1 for CAPEX investments.")
        if candidate_end is not None and candidate_end < candidate_start:
            raise InvalidInvestmentDataError("period_end cannot be before period_start for CAPEX investments.")

    # Apply updates
    for field, value in update_data.items():
        if field == "cost_type":
            setattr(investment, field, value.upper())
        elif field == "category":
            setattr(investment, field, value.lower())
        elif field == "currency":
            setattr(investment, field, value.upper())
        else:
            setattr(investment, field, value)

    if candidate_cost_type == "OPEX":
        investment.amortisation_years = None

    investment.updated_at = datetime.now(timezone.utc)
    db.commit()
    db.refresh(investment)
    return investment


def delete_investment(db: Session, assessment: Assessment, investment_id: uuid.UUID) -> None:
    """
    Deletes a security investment, strictly scoped to the specified assessment.
    """
    investment = get_investment(db, assessment, investment_id)
    db.delete(investment)
    db.commit()
