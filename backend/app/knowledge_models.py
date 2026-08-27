"""
Knowledge Base: versioned, organisation-agnostic domain knowledge
(ADR-002). Cascade/correlation tables hold structure and industry-typical
defaults only, never organisation-specific magnitude (ADR-004). Every
assessment pins to exactly one KnowledgeBaseVersion at creation time and
never moves off it automatically (ADR-011).
"""
import uuid
from datetime import datetime, timezone

from sqlalchemy import Boolean, DateTime, ForeignKey, Integer, Numeric, String, Text
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.database import Base


def _uuid() -> uuid.UUID:
    return uuid.uuid4()


def _now() -> datetime:
    return datetime.now(timezone.utc)


class KnowledgeBaseVersion(Base):
    __tablename__ = "knowledge_base_versions"

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=_uuid)
    label: Mapped[str] = mapped_column(String(20), unique=True, nullable=False)  # e.g. "v1.0"
    released_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_now)
    is_current: Mapped[bool] = mapped_column(Boolean, default=False)
    changelog: Mapped[str | None] = mapped_column(Text, nullable=True)


class RiskModel(Base):
    """
    A scenario definition at the knowledge level (e.g. "Ransomware").
    sequence_number is not cosmetic — see the ordering-contract note in
    docs/SCHEMA.md and docs/TASKS.md. Every read feeding quantivis_core
    must ORDER BY sequence_number.
    """
    __tablename__ = "risk_models"

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=_uuid)
    knowledge_base_version_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("knowledge_base_versions.id"), nullable=False
    )
    code: Mapped[str] = mapped_column(String(100), nullable=False)  # stable across versions
    name: Mapped[str] = mapped_column(String(255), nullable=False)
    description: Mapped[str | None] = mapped_column(Text, nullable=True)
    sequence_number: Mapped[int] = mapped_column(Integer, nullable=False)

    # "Reference Model v1" baseline FAIR parameters (QUAN-13 design
    # investigation, Section E). Quantivis's own internally-authored
    # starting assumption, sourced from one validated historical
    # calibration exercise -- not an industry benchmark, not empirically
    # validated across multiple organisations. To be replaced or
    # supplemented as real evidence accumulates. Nullable: populated by a
    # separate seed-script step (QUAN-13), not this migration.
    baseline_tef_min: Mapped[float | None] = mapped_column(Numeric, nullable=True)
    baseline_tef_ml: Mapped[float | None] = mapped_column(Numeric, nullable=True)
    baseline_tef_max: Mapped[float | None] = mapped_column(Numeric, nullable=True)
    baseline_vulnerability: Mapped[float | None] = mapped_column(Numeric, nullable=True)
    baseline_primary_loss_min: Mapped[float | None] = mapped_column(Numeric, nullable=True)
    baseline_primary_loss_ml: Mapped[float | None] = mapped_column(Numeric, nullable=True)
    baseline_primary_loss_max: Mapped[float | None] = mapped_column(Numeric, nullable=True)
    baseline_fx_share: Mapped[float | None] = mapped_column(Numeric, nullable=True)
    baseline_secondary_probability: Mapped[float | None] = mapped_column(Numeric, nullable=True)
    baseline_secondary_loss_min: Mapped[float | None] = mapped_column(Numeric, nullable=True)
    baseline_secondary_loss_ml: Mapped[float | None] = mapped_column(Numeric, nullable=True)
    baseline_secondary_loss_max: Mapped[float | None] = mapped_column(Numeric, nullable=True)


class Control(Base):
    __tablename__ = "controls"

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=_uuid)
    knowledge_base_version_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("knowledge_base_versions.id"), nullable=False
    )
    code: Mapped[str] = mapped_column(String(100), nullable=False)  # e.g. "mfa", "pam"
    name: Mapped[str] = mapped_column(String(255), nullable=False)
    description: Mapped[str | None] = mapped_column(Text, nullable=True)
    category: Mapped[str | None] = mapped_column(String(100), nullable=True)
    typical_implementation_cost_min: Mapped[float | None] = mapped_column(Numeric, nullable=True)
    typical_implementation_cost_ml: Mapped[float | None] = mapped_column(Numeric, nullable=True)
    typical_implementation_cost_max: Mapped[float | None] = mapped_column(Numeric, nullable=True)
    typical_operating_cost_min: Mapped[float | None] = mapped_column(Numeric, nullable=True)
    typical_operating_cost_ml: Mapped[float | None] = mapped_column(Numeric, nullable=True)
    typical_operating_cost_max: Mapped[float | None] = mapped_column(Numeric, nullable=True)


class FairMappingRule(Base):
    """
    Maturity -> FAIR parameter mapping. rationale and source_citation are
    NOT NULL by design: an unsourced mapping is exactly the failure mode
    that makes this platform's numbers indefensible under board or
    examiner questioning. Authored on paper before this table is seeded
    (QUAN-11).
    """
    __tablename__ = "fair_mapping_rules"

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=_uuid)
    knowledge_base_version_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("knowledge_base_versions.id"), nullable=False
    )
    control_code: Mapped[str] = mapped_column(String(100), nullable=False)
    maturity_level: Mapped[str] = mapped_column(String(20), nullable=False)
    # not_implemented | basic | intermediate | advanced -- plain string,
    # not a Postgres ENUM, so this vocabulary can be extended without a
    # migration if a future maturity model needs finer grades.
    target_parameter: Mapped[str] = mapped_column(String(50), nullable=False)  # e.g. "vulnerability"
    adjustment_type: Mapped[str] = mapped_column(String(20), nullable=False)  # "multiplier" | "absolute"
    adjustment_value: Mapped[float] = mapped_column(Numeric, nullable=False)
    rationale: Mapped[str] = mapped_column(Text, nullable=False)
    source_citation: Mapped[str] = mapped_column(String(500), nullable=False)


class CascadeRuleDefault(Base):
    """Structure + industry-typical defaults only (ADR-004). Organisation-
    specific magnitude lives in CalibratedCascadeRule, not here."""
    __tablename__ = "cascade_rule_defaults"

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=_uuid)
    knowledge_base_version_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("knowledge_base_versions.id"), nullable=False
    )
    trigger_risk_model_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("risk_models.id"), nullable=False)
    affected_risk_model_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("risk_models.id"), nullable=False)
    default_uplift_min: Mapped[float] = mapped_column(Numeric, nullable=False)
    default_uplift_max: Mapped[float] = mapped_column(Numeric, nullable=False)
    sequence_number: Mapped[int] = mapped_column(Integer, nullable=False)  # ordering contract


class CorrelationDefault(Base):
    """Structure + industry-typical defaults only (ADR-004)."""
    __tablename__ = "correlation_defaults"

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=_uuid)
    knowledge_base_version_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("knowledge_base_versions.id"), nullable=False
    )
    risk_model_a_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("risk_models.id"), nullable=False)
    risk_model_b_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("risk_models.id"), nullable=False)
    default_coefficient_min: Mapped[float] = mapped_column(Numeric, nullable=False)
    default_coefficient_max: Mapped[float] = mapped_column(Numeric, nullable=False)
