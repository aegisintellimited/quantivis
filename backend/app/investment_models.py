"""
Security Investment model (QUAN-54).

Granular, assessment-scoped investment line items supporting both actual
organisational spend and reference/typical benchmark costs. Establishes the
cost denominator for Programme Value and Cost-Effectiveness calculations:
Annualised Investment = Annual OPEX + Amortised CAPEX.
"""
from __future__ import annotations

import uuid
from datetime import date, datetime, timezone
from decimal import Decimal
from typing import TYPE_CHECKING

from sqlalchemy import Boolean, Date, DateTime, ForeignKey, Integer, Numeric, String, Text
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.database import Base

if TYPE_CHECKING:
    from app.assessment_models import Assessment
    from app.models import User


def _uuid() -> uuid.UUID:
    return uuid.uuid4()


def _now() -> datetime:
    return datetime.now(timezone.utc)


class SecurityInvestment(Base):
    """
    Granular security investment line item associated with an Assessment (QUAN-54).
    Supports both actual organisational spend and reference/typical costs.
    """
    __tablename__ = "security_investments"

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=_uuid)
    assessment_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("assessments.id", ondelete="CASCADE"), nullable=False, index=True
    )

    # Investment Identification
    name: Mapped[str] = mapped_column(String(255), nullable=False)
    category: Mapped[str] = mapped_column(String(50), nullable=False)
    # product_licence | internal_headcount | mssp | professional_services | infrastructure

    # Financial Properties
    cost_type: Mapped[str] = mapped_column(String(20), nullable=False)  # OPEX | CAPEX
    amount: Mapped[Decimal] = mapped_column(Numeric(precision=18, scale=2), nullable=False)
    currency: Mapped[str] = mapped_column(String(3), nullable=False)  # ISO 4217 code, e.g. "USD", "NGN", "EUR"

    # Temporal & Amortisation Bounds
    period_start: Mapped[date] = mapped_column(Date, nullable=False)
    period_end: Mapped[date | None] = mapped_column(Date, nullable=True)  # Required for OPEX
    amortisation_years: Mapped[int | None] = mapped_column(Integer, nullable=True)  # Required for CAPEX

    # Scope & Methodology
    control_code: Mapped[str | None] = mapped_column(String(100), nullable=True, index=True)
    is_reference_cost: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    notes: Mapped[str | None] = mapped_column(Text, nullable=True)

    # Audit Trail
    created_by: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("users.id", ondelete="RESTRICT"), nullable=False
    )
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_now, nullable=False)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=_now, onupdate=_now, nullable=False
    )

    assessment: Mapped["Assessment"] = relationship("Assessment", back_populates="investments")
    creator: Mapped["User"] = relationship("User")
