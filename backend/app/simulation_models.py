"""
Quantivis Core execution results (ADR-005), Decision Analytics
(ADR-009 -- Control ROI vs. Investment Analysis are distinct), and
Reporting (ADR-010 -- every loss figure gross of insurance).

report_type (decision #4) is a plain string column, not a Postgres ENUM,
deliberately: adding a new report type should never require a migration.
Enforce the allowed set at the API/Pydantic layer instead, where it's
cheap to extend as each report type is actually built.
"""
import uuid
from datetime import datetime, timezone

from sqlalchemy import Boolean, DateTime, ForeignKey, Numeric, String
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import Mapped, mapped_column

from app.database import Base


def _uuid() -> uuid.UUID:
    return uuid.uuid4()


def _now() -> datetime:
    return datetime.now(timezone.utc)


class SimulationRun(Base):
    __tablename__ = "simulation_runs"

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=_uuid)
    assessment_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("assessments.id"), nullable=False)
    status: Mapped[str] = mapped_column(String(20), default="pending")
    # pending | running | completed | failed
    trials: Mapped[int] = mapped_column(default=10000)
    seed: Mapped[int] = mapped_column(default=42)
    correlated: Mapped[bool] = mapped_column(Boolean, default=True)
    engine_version: Mapped[str | None] = mapped_column(String(50), nullable=True)
    input_state_fingerprint: Mapped[str | None] = mapped_column(String(64), nullable=True)
    git_commit_sha: Mapped[str | None] = mapped_column(String(40), nullable=True)
    contract_version: Mapped[str | None] = mapped_column(String(32), nullable=True)
    knowledge_base_version_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("knowledge_base_versions.id"), nullable=False
    )  # frozen at run time, redundant with assessment's for absolute reproducibility
    started_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    completed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)

    # Gross of insurance, per ADR-010 -- API/frontend must label these
    # explicitly; nothing here computes a net-of-insurance figure.
    eal_mean: Mapped[float | None] = mapped_column(Numeric, nullable=True)
    eal_median: Mapped[float | None] = mapped_column(Numeric, nullable=True)
    p95: Mapped[float | None] = mapped_column(Numeric, nullable=True)
    p99: Mapped[float | None] = mapped_column(Numeric, nullable=True)

    # Reference Model v1 baseline exposure metrics (QUAN-53) -- inherent risk
    # gross of insurance (ADR-010), calculated from the same simulation execution.
    baseline_eal_mean: Mapped[float | None] = mapped_column(Numeric, nullable=True)
    baseline_eal_median: Mapped[float | None] = mapped_column(Numeric, nullable=True)
    baseline_p95: Mapped[float | None] = mapped_column(Numeric, nullable=True)
    baseline_p99: Mapped[float | None] = mapped_column(Numeric, nullable=True)


class SimulationScenarioResult(Base):
    __tablename__ = "simulation_scenario_results"

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=_uuid)
    simulation_run_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("simulation_runs.id"), nullable=False)
    risk_model_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("risk_models.id"), nullable=False)
    mean: Mapped[float] = mapped_column(Numeric, nullable=False)
    median: Mapped[float] = mapped_column(Numeric, nullable=False)
    p95: Mapped[float] = mapped_column(Numeric, nullable=False)
    p99: Mapped[float] = mapped_column(Numeric, nullable=False)
    contribution_pct: Mapped[float | None] = mapped_column(Numeric, nullable=True)

    # Reference Model v1 baseline scenario metrics (QUAN-53)
    baseline_mean: Mapped[float | None] = mapped_column(Numeric, nullable=True)
    baseline_median: Mapped[float | None] = mapped_column(Numeric, nullable=True)
    baseline_p95: Mapped[float | None] = mapped_column(Numeric, nullable=True)
    baseline_p99: Mapped[float | None] = mapped_column(Numeric, nullable=True)


# --- Decision Analytics (ADR-009) ---

class ControlRoiResult(Base):
    """Individual controls, evaluated one at a time against the same
    baseline -- existing run_control_roi() behaviour."""
    __tablename__ = "control_roi_results"

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=_uuid)
    simulation_run_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("simulation_runs.id"), nullable=False)
    control_code: Mapped[str] = mapped_column(String(100), nullable=False)
    baseline_mean: Mapped[float] = mapped_column(Numeric, nullable=False)
    controlled_mean: Mapped[float] = mapped_column(Numeric, nullable=False)
    risk_reduction: Mapped[float] = mapped_column(Numeric, nullable=False)
    cost: Mapped[float] = mapped_column(Numeric, nullable=False)
    roi: Mapped[float] = mapped_column(Numeric, nullable=False)


class InvestmentBundle(Base):
    """Portfolios of controls evaluated together -- NEW engine work
    (QUAN-17), doesn't exist in the engine today."""
    __tablename__ = "investment_bundles"

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=_uuid)
    assessment_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("assessments.id"), nullable=False)
    name: Mapped[str] = mapped_column(String(255), nullable=False)
    created_by: Mapped[uuid.UUID] = mapped_column(ForeignKey("users.id"), nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_now)


class InvestmentBundleControl(Base):
    __tablename__ = "investment_bundle_controls"

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=_uuid)
    investment_bundle_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("investment_bundles.id"), nullable=False
    )
    control_code: Mapped[str] = mapped_column(String(100), nullable=False)
    target_effectiveness_override: Mapped[float | None] = mapped_column(Numeric, nullable=True)


class InvestmentBundleResult(Base):
    __tablename__ = "investment_bundle_results"

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=_uuid)
    investment_bundle_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("investment_bundles.id"), nullable=False
    )
    simulation_run_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("simulation_runs.id"), nullable=False)
    combined_mean: Mapped[float] = mapped_column(Numeric, nullable=False)
    combined_risk_reduction: Mapped[float] = mapped_column(Numeric, nullable=False)
    combined_cost: Mapped[float] = mapped_column(Numeric, nullable=False)
    combined_roi: Mapped[float] = mapped_column(Numeric, nullable=False)
    payback_period_months: Mapped[float | None] = mapped_column(Numeric, nullable=True)


class ControlPrioritisation(Base):
    __tablename__ = "control_prioritisation"

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=_uuid)
    assessment_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("assessments.id"), nullable=False)
    control_code: Mapped[str] = mapped_column(String(100), nullable=False)
    sequence_order: Mapped[int] = mapped_column(nullable=False)
    planned_period: Mapped[str | None] = mapped_column(String(20), nullable=True)  # e.g. "2027-Q1"
    notes: Mapped[str | None] = mapped_column(String(1000), nullable=True)


# --- Reporting ---

class Report(Base):
    __tablename__ = "reports"

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=_uuid)
    assessment_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("assessments.id"), nullable=False)
    simulation_run_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("simulation_runs.id"), nullable=False)
    report_type: Mapped[str] = mapped_column(String(50), nullable=False)  # see module docstring
    generated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_now)
    file_path: Mapped[str] = mapped_column(String(500), nullable=False)
