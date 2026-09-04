"""
Per-organisation data: Assessment Module (ADR-007 — Incident History lives
here, not the Knowledge Library), Calibration Engine output (ADR-004 —
organisation-specific magnitude), and the Review Gate (ADR-006).

Decisions locked in (see docs/SCHEMA.md open questions, resolved):
  1. Business impact fields are columns on `assessments`, not a child
     table -- they're 1:1 with an assessment and always fetched together.
  2. `assessment_risk_model_selections` is a real join table even though
     the MVP always selects every applicable risk model by default --
     opening scenario selection later is then a UI change, not a schema
     change.
  3. `calibration_edit_log` is built now, not deferred -- gaps in an
     audit trail can't be backfilled once a review has already happened,
     unlike the other three decisions here.
"""
import uuid
from datetime import datetime, timezone
from typing import TYPE_CHECKING

from sqlalchemy import DateTime, ForeignKey, Integer, Numeric, String, Text, UniqueConstraint
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.database import Base
from app.investment_models import SecurityInvestment


def _uuid() -> uuid.UUID:
    return uuid.uuid4()


def _now() -> datetime:
    return datetime.now(timezone.utc)


class Assessment(Base):
    __tablename__ = "assessments"

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=_uuid)
    organisation_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("organisations.id"), nullable=False)
    knowledge_base_version_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("knowledge_base_versions.id"), nullable=False
    )  # pinned at creation, per ADR-011 -- never changes automatically
    status: Mapped[str] = mapped_column(String(20), default="draft")
    # draft | calibrated | in_review | approved | simulated

    # Organisation Profile
    industry: Mapped[str | None] = mapped_column(String(255), nullable=True)
    country: Mapped[str | None] = mapped_column(String(255), nullable=True)
    annual_revenue: Mapped[float | None] = mapped_column(Numeric, nullable=True)
    employees: Mapped[int | None] = mapped_column(Integer, nullable=True)
    customer_count: Mapped[int | None] = mapped_column(Integer, nullable=True)
    business_units: Mapped[str | None] = mapped_column(Text, nullable=True)
    cloud_providers: Mapped[str | None] = mapped_column(Text, nullable=True)
    critical_applications: Mapped[str | None] = mapped_column(Text, nullable=True)
    critical_third_parties: Mapped[str | None] = mapped_column(Text, nullable=True)
    regulatory_frameworks: Mapped[str | None] = mapped_column(Text, nullable=True)

    # Business Impact -- columns per decision #1 above
    avg_revenue_per_day: Mapped[float | None] = mapped_column(Numeric, nullable=True)
    max_tolerable_outage_hours: Mapped[float | None] = mapped_column(Numeric, nullable=True)
    annual_cyber_budget: Mapped[float | None] = mapped_column(Numeric, nullable=True)

    created_by: Mapped[uuid.UUID] = mapped_column(ForeignKey("users.id"), nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_now)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_now, onupdate=_now)

    risk_model_selections: Mapped[list["AssessmentRiskModelSelection"]] = relationship(
        back_populates="assessment", cascade="all, delete-orphan"
    )
    control_responses: Mapped[list["AssessmentControlResponse"]] = relationship(
        back_populates="assessment", cascade="all, delete-orphan"
    )
    investments: Mapped[list["SecurityInvestment"]] = relationship(
        "SecurityInvestment", back_populates="assessment", cascade="all, delete-orphan"
    )


class AssessmentRiskModelSelection(Base):
    """
    Join table, built now per decision #2 even though the MVP always
    selects every applicable risk model. Costs nothing today; makes
    opening scenario selection later a UI change, not a migration.
    """
    __tablename__ = "assessment_risk_model_selections"

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=_uuid)
    assessment_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("assessments.id"), nullable=False)
    risk_model_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("risk_models.id"), nullable=False)

    assessment: Mapped["Assessment"] = relationship(back_populates="risk_model_selections")


class AssessmentControlResponse(Base):
    __tablename__ = "assessment_control_responses"

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=_uuid)
    assessment_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("assessments.id"), nullable=False)
    control_code: Mapped[str] = mapped_column(String(100), nullable=False)
    maturity_level: Mapped[str] = mapped_column(String(20), nullable=False)

    assessment: Mapped["Assessment"] = relationship(back_populates="control_responses")


class IncidentHistory(Base):
    """Per-organisation data (ADR-007), not Knowledge Library content."""
    __tablename__ = "incident_history"

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=_uuid)
    organisation_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("organisations.id"), nullable=False)
    risk_model_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("risk_models.id"), nullable=True)
    incident_date: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    description: Mapped[str] = mapped_column(Text, nullable=False)
    estimated_loss: Mapped[float | None] = mapped_column(Numeric, nullable=True)
    source: Mapped[str | None] = mapped_column(String(255), nullable=True)


# --- Calibration Engine output (ADR-004) ---

class CalibratedScenario(Base):
    __tablename__ = "calibrated_scenarios"

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=_uuid)
    assessment_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("assessments.id"), nullable=False)
    risk_model_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("risk_models.id"), nullable=False)
    sequence_number: Mapped[int] = mapped_column(Integer, nullable=False)
    # copied from risk_models at calibration time -- re-ordering the
    # Knowledge Base later never silently reorders an already-calibrated
    # assessment (ordering contract, see docs/SCHEMA.md)

    tef_min: Mapped[float] = mapped_column(Numeric, nullable=False)
    tef_ml: Mapped[float] = mapped_column(Numeric, nullable=False)
    tef_max: Mapped[float] = mapped_column(Numeric, nullable=False)
    vulnerability: Mapped[float] = mapped_column(Numeric, nullable=False)
    primary_loss_min: Mapped[float] = mapped_column(Numeric, nullable=False)
    primary_loss_ml: Mapped[float] = mapped_column(Numeric, nullable=False)
    primary_loss_max: Mapped[float] = mapped_column(Numeric, nullable=False)
    fx_share: Mapped[float | None] = mapped_column(Numeric, nullable=True)
    secondary_probability: Mapped[float | None] = mapped_column(Numeric, nullable=True)
    secondary_loss_min: Mapped[float | None] = mapped_column(Numeric, nullable=True)
    secondary_loss_ml: Mapped[float | None] = mapped_column(Numeric, nullable=True)
    secondary_loss_max: Mapped[float | None] = mapped_column(Numeric, nullable=True)
    confidence: Mapped[str | None] = mapped_column(String(50), nullable=True)


class CalibratedCascadeRule(Base):
    __tablename__ = "calibrated_cascade_rules"

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=_uuid)
    assessment_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("assessments.id"), nullable=False)
    trigger_scenario_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("calibrated_scenarios.id"), nullable=False
    )
    affected_scenario_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("calibrated_scenarios.id"), nullable=False
    )
    uplift: Mapped[float] = mapped_column(Numeric, nullable=False)  # org-specific magnitude
    sequence_number: Mapped[int] = mapped_column(Integer, nullable=False)  # ordering contract


class CalibratedCorrelation(Base):
    __tablename__ = "calibrated_correlations"

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=_uuid)
    assessment_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("assessments.id"), nullable=False)
    scenario_a_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("calibrated_scenarios.id"), nullable=False)
    scenario_b_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("calibrated_scenarios.id"), nullable=False)
    coefficient: Mapped[float] = mapped_column(Numeric, nullable=False)


class CalibrationAppliedRule(Base):
    """
    Audit trail (QUAN-13 Phase 4): which specific FairMappingRule row --
    one particular maturity-level row per control, never all four --
    contributed to a calibrated parameter, and whether the organisation's
    answer was explicit or defaulted. NOT a calibration factor: no
    residual_exposure_fraction/calibration_factor/blended_risk_score
    field exists here or is intended -- the fraction stays a transient
    calculation, reproducible from these rows via a join to
    FairMappingRule (target_parameter, adjustment_value, basis,
    rationale, source_citation), never cached as its own column.

    assessment_id is denormalized here directly, mirroring the existing
    precedent set by CalibratedCascadeRule/CalibratedCorrelation (both
    already carry assessment_id alongside a calibrated_scenarios-
    referencing FK) -- needed for the same reasons: assessment-scoped
    bulk delete during recalibration, and assessment-scoped Review Gate
    queries without an extra join hop.

    answer_source ("explicit" | "defaulted_unanswered") must be
    persisted here, not re-derived from AssessmentControlResponse's
    current state -- control responses are mutable and can change
    between calibration runs, so this is a fact about THIS calibration
    run, not recoverable later from current data.

    All FKs are ON DELETE NO ACTION, matching every other FK in the
    assessments/calibrated_scenarios/calibrated_cascade_rules/
    calibrated_correlations subsystem (confirmed: 19 of 19 existing FKs
    there are NO ACTION). This is a historical audit record, not a live
    mapping table -- NO ACTION protects the audit trail rather than
    silently destroying it. Delete-and-replace recalibration doesn't
    need cascade: because assessment_id is denormalized onto this table
    and its two siblings, all three can be deleted directly by
    assessment_id, before calibrated_scenarios itself, with no
    dependency on Postgres cascade behaviour.
    """
    __tablename__ = "calibration_applied_rules"
    __table_args__ = (
        UniqueConstraint(
            "calibrated_scenario_id", "fair_mapping_rule_id",
            name="uq_calibration_applied_rules_scenario_rule",
        ),
    )

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=_uuid)
    assessment_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("assessments.id"), nullable=False, index=True)
    calibrated_scenario_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("calibrated_scenarios.id"), nullable=False
    )
    fair_mapping_rule_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("fair_mapping_rules.id"), nullable=False, index=True
    )
    answer_source: Mapped[str] = mapped_column(String(30), nullable=False)


# --- Review Gate (ADR-006) ---

class CalibrationReview(Base):
    __tablename__ = "calibration_reviews"

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=_uuid)
    assessment_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("assessments.id"), nullable=False)
    reviewed_by: Mapped[uuid.UUID] = mapped_column(ForeignKey("users.id"), nullable=False)
    status: Mapped[str] = mapped_column(String(20), nullable=False)  # pending | approved | rejected
    reviewed_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_now)
    notes: Mapped[str | None] = mapped_column(Text, nullable=True)


class CalibrationEditLog(Base):
    """
    Built now per decision #3: without this, "was this number always
    0.4, or did someone change it during review" is permanently
    unanswerable for any review that happens before the table exists.
    Every edit made at the Review Gate writes one row here.
    """
    __tablename__ = "calibration_edit_log"

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=_uuid)
    assessment_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("assessments.id"), nullable=False)
    calibration_review_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("calibration_reviews.id"), nullable=True
    )
    edited_by: Mapped[uuid.UUID] = mapped_column(ForeignKey("users.id"), nullable=False)
    edited_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_now)
    table_name: Mapped[str] = mapped_column(String(100), nullable=False)
    # e.g. "calibrated_scenarios", "calibrated_cascade_rules"
    record_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), nullable=False)
    field_name: Mapped[str] = mapped_column(String(100), nullable=False)
    old_value: Mapped[str | None] = mapped_column(Text, nullable=True)
    new_value: Mapped[str | None] = mapped_column(Text, nullable=True)
