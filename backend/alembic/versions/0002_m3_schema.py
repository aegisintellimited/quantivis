"""M3 schema: Knowledge Base, Assessment, Calibration, Review Gate,
Simulation, Decision Analytics, Reporting

Revision ID: 0002
Revises: 0001
Create Date: 2026-07-28

"""
from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "0002"
down_revision: Union[str, None] = "0001"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    # --- Knowledge Base (ADR-002, ADR-004, ADR-011) ---

    op.create_table(
        "knowledge_base_versions",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column("label", sa.String(20), nullable=False, unique=True),
        sa.Column("released_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("is_current", sa.Boolean(), nullable=False, server_default=sa.false()),
        sa.Column("changelog", sa.Text(), nullable=True),
    )

    op.create_table(
        "risk_models",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column(
            "knowledge_base_version_id", postgresql.UUID(as_uuid=True),
            sa.ForeignKey("knowledge_base_versions.id"), nullable=False,
        ),
        sa.Column("code", sa.String(100), nullable=False),
        sa.Column("name", sa.String(255), nullable=False),
        sa.Column("description", sa.Text(), nullable=True),
        sa.Column("sequence_number", sa.Integer(), nullable=False),
    )

    op.create_table(
        "controls",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column(
            "knowledge_base_version_id", postgresql.UUID(as_uuid=True),
            sa.ForeignKey("knowledge_base_versions.id"), nullable=False,
        ),
        sa.Column("code", sa.String(100), nullable=False),
        sa.Column("name", sa.String(255), nullable=False),
        sa.Column("description", sa.Text(), nullable=True),
        sa.Column("category", sa.String(100), nullable=True),
        sa.Column("typical_implementation_cost_min", sa.Numeric(), nullable=True),
        sa.Column("typical_implementation_cost_ml", sa.Numeric(), nullable=True),
        sa.Column("typical_implementation_cost_max", sa.Numeric(), nullable=True),
        sa.Column("typical_operating_cost_min", sa.Numeric(), nullable=True),
        sa.Column("typical_operating_cost_ml", sa.Numeric(), nullable=True),
        sa.Column("typical_operating_cost_max", sa.Numeric(), nullable=True),
    )

    op.create_table(
        "fair_mapping_rules",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column(
            "knowledge_base_version_id", postgresql.UUID(as_uuid=True),
            sa.ForeignKey("knowledge_base_versions.id"), nullable=False,
        ),
        sa.Column("control_code", sa.String(100), nullable=False),
        sa.Column("maturity_level", sa.String(20), nullable=False),
        sa.Column("target_parameter", sa.String(50), nullable=False),
        sa.Column("adjustment_type", sa.String(20), nullable=False),
        sa.Column("adjustment_value", sa.Numeric(), nullable=False),
        sa.Column("rationale", sa.Text(), nullable=False),
        sa.Column("source_citation", sa.String(500), nullable=False),
    )

    op.create_table(
        "cascade_rule_defaults",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column(
            "knowledge_base_version_id", postgresql.UUID(as_uuid=True),
            sa.ForeignKey("knowledge_base_versions.id"), nullable=False,
        ),
        sa.Column("trigger_risk_model_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("risk_models.id"), nullable=False),
        sa.Column("affected_risk_model_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("risk_models.id"), nullable=False),
        sa.Column("default_uplift_min", sa.Numeric(), nullable=False),
        sa.Column("default_uplift_max", sa.Numeric(), nullable=False),
        sa.Column("sequence_number", sa.Integer(), nullable=False),
    )

    op.create_table(
        "correlation_defaults",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column(
            "knowledge_base_version_id", postgresql.UUID(as_uuid=True),
            sa.ForeignKey("knowledge_base_versions.id"), nullable=False,
        ),
        sa.Column("risk_model_a_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("risk_models.id"), nullable=False),
        sa.Column("risk_model_b_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("risk_models.id"), nullable=False),
        sa.Column("default_coefficient_min", sa.Numeric(), nullable=False),
        sa.Column("default_coefficient_max", sa.Numeric(), nullable=False),
    )

    # --- Assessment Module (ADR-007) ---

    op.create_table(
        "assessments",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column("organisation_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("organisations.id"), nullable=False),
        sa.Column(
            "knowledge_base_version_id", postgresql.UUID(as_uuid=True),
            sa.ForeignKey("knowledge_base_versions.id"), nullable=False,
        ),
        sa.Column("status", sa.String(20), nullable=False, server_default="draft"),
        sa.Column("industry", sa.String(255), nullable=True),
        sa.Column("country", sa.String(255), nullable=True),
        sa.Column("annual_revenue", sa.Numeric(), nullable=True),
        sa.Column("employees", sa.Integer(), nullable=True),
        sa.Column("customer_count", sa.Integer(), nullable=True),
        sa.Column("business_units", sa.Text(), nullable=True),
        sa.Column("cloud_providers", sa.Text(), nullable=True),
        sa.Column("critical_applications", sa.Text(), nullable=True),
        sa.Column("critical_third_parties", sa.Text(), nullable=True),
        sa.Column("regulatory_frameworks", sa.Text(), nullable=True),
        sa.Column("avg_revenue_per_day", sa.Numeric(), nullable=True),
        sa.Column("max_tolerable_outage_hours", sa.Numeric(), nullable=True),
        sa.Column("annual_cyber_budget", sa.Numeric(), nullable=True),
        sa.Column("created_by", postgresql.UUID(as_uuid=True), sa.ForeignKey("users.id"), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
    )

    op.create_table(
        "assessment_risk_model_selections",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column("assessment_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("assessments.id"), nullable=False),
        sa.Column("risk_model_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("risk_models.id"), nullable=False),
    )

    op.create_table(
        "assessment_control_responses",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column("assessment_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("assessments.id"), nullable=False),
        sa.Column("control_code", sa.String(100), nullable=False),
        sa.Column("maturity_level", sa.String(20), nullable=False),
    )

    op.create_table(
        "incident_history",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column("organisation_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("organisations.id"), nullable=False),
        sa.Column("risk_model_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("risk_models.id"), nullable=True),
        sa.Column("incident_date", sa.DateTime(timezone=True), nullable=False),
        sa.Column("description", sa.Text(), nullable=False),
        sa.Column("estimated_loss", sa.Numeric(), nullable=True),
        sa.Column("source", sa.String(255), nullable=True),
    )

    # --- Calibration Engine output (ADR-004) ---

    op.create_table(
        "calibrated_scenarios",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column("assessment_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("assessments.id"), nullable=False),
        sa.Column("risk_model_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("risk_models.id"), nullable=False),
        sa.Column("sequence_number", sa.Integer(), nullable=False),
        sa.Column("tef_min", sa.Numeric(), nullable=False),
        sa.Column("tef_ml", sa.Numeric(), nullable=False),
        sa.Column("tef_max", sa.Numeric(), nullable=False),
        sa.Column("vulnerability", sa.Numeric(), nullable=False),
        sa.Column("primary_loss_min", sa.Numeric(), nullable=False),
        sa.Column("primary_loss_ml", sa.Numeric(), nullable=False),
        sa.Column("primary_loss_max", sa.Numeric(), nullable=False),
        sa.Column("fx_share", sa.Numeric(), nullable=True),
        sa.Column("secondary_probability", sa.Numeric(), nullable=True),
        sa.Column("secondary_loss_min", sa.Numeric(), nullable=True),
        sa.Column("secondary_loss_ml", sa.Numeric(), nullable=True),
        sa.Column("secondary_loss_max", sa.Numeric(), nullable=True),
        sa.Column("confidence", sa.String(50), nullable=True),
    )

    op.create_table(
        "calibrated_cascade_rules",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column("assessment_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("assessments.id"), nullable=False),
        sa.Column("trigger_scenario_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("calibrated_scenarios.id"), nullable=False),
        sa.Column("affected_scenario_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("calibrated_scenarios.id"), nullable=False),
        sa.Column("uplift", sa.Numeric(), nullable=False),
        sa.Column("sequence_number", sa.Integer(), nullable=False),
    )

    op.create_table(
        "calibrated_correlations",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column("assessment_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("assessments.id"), nullable=False),
        sa.Column("scenario_a_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("calibrated_scenarios.id"), nullable=False),
        sa.Column("scenario_b_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("calibrated_scenarios.id"), nullable=False),
        sa.Column("coefficient", sa.Numeric(), nullable=False),
    )

    # --- Review Gate (ADR-006) ---

    op.create_table(
        "calibration_reviews",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column("assessment_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("assessments.id"), nullable=False),
        sa.Column("reviewed_by", postgresql.UUID(as_uuid=True), sa.ForeignKey("users.id"), nullable=False),
        sa.Column("status", sa.String(20), nullable=False),
        sa.Column("reviewed_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("notes", sa.Text(), nullable=True),
    )

    op.create_table(
        "calibration_edit_log",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column("assessment_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("assessments.id"), nullable=False),
        sa.Column("calibration_review_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("calibration_reviews.id"), nullable=True),
        sa.Column("edited_by", postgresql.UUID(as_uuid=True), sa.ForeignKey("users.id"), nullable=False),
        sa.Column("edited_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("table_name", sa.String(100), nullable=False),
        sa.Column("record_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("field_name", sa.String(100), nullable=False),
        sa.Column("old_value", sa.Text(), nullable=True),
        sa.Column("new_value", sa.Text(), nullable=True),
    )

    # --- Quantivis Core execution (ADR-005) ---

    op.create_table(
        "simulation_runs",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column("assessment_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("assessments.id"), nullable=False),
        sa.Column("status", sa.String(20), nullable=False, server_default="pending"),
        sa.Column("trials", sa.Integer(), nullable=False, server_default="10000"),
        sa.Column("seed", sa.Integer(), nullable=False, server_default="42"),
        sa.Column("correlated", sa.Boolean(), nullable=False, server_default=sa.true()),
        sa.Column("engine_version", sa.String(50), nullable=True),
        sa.Column(
            "knowledge_base_version_id", postgresql.UUID(as_uuid=True),
            sa.ForeignKey("knowledge_base_versions.id"), nullable=False,
        ),
        sa.Column("started_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("completed_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("eal_mean", sa.Numeric(), nullable=True),
        sa.Column("eal_median", sa.Numeric(), nullable=True),
        sa.Column("p95", sa.Numeric(), nullable=True),
        sa.Column("p99", sa.Numeric(), nullable=True),
    )

    op.create_table(
        "simulation_scenario_results",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column("simulation_run_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("simulation_runs.id"), nullable=False),
        sa.Column("risk_model_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("risk_models.id"), nullable=False),
        sa.Column("mean", sa.Numeric(), nullable=False),
        sa.Column("median", sa.Numeric(), nullable=False),
        sa.Column("p95", sa.Numeric(), nullable=False),
        sa.Column("p99", sa.Numeric(), nullable=False),
        sa.Column("contribution_pct", sa.Numeric(), nullable=True),
    )

    # --- Decision Analytics (ADR-009) ---

    op.create_table(
        "control_roi_results",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column("simulation_run_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("simulation_runs.id"), nullable=False),
        sa.Column("control_code", sa.String(100), nullable=False),
        sa.Column("baseline_mean", sa.Numeric(), nullable=False),
        sa.Column("controlled_mean", sa.Numeric(), nullable=False),
        sa.Column("risk_reduction", sa.Numeric(), nullable=False),
        sa.Column("cost", sa.Numeric(), nullable=False),
        sa.Column("roi", sa.Numeric(), nullable=False),
    )

    op.create_table(
        "investment_bundles",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column("assessment_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("assessments.id"), nullable=False),
        sa.Column("name", sa.String(255), nullable=False),
        sa.Column("created_by", postgresql.UUID(as_uuid=True), sa.ForeignKey("users.id"), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
    )

    op.create_table(
        "investment_bundle_controls",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column("investment_bundle_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("investment_bundles.id"), nullable=False),
        sa.Column("control_code", sa.String(100), nullable=False),
        sa.Column("target_effectiveness_override", sa.Numeric(), nullable=True),
    )

    op.create_table(
        "investment_bundle_results",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column("investment_bundle_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("investment_bundles.id"), nullable=False),
        sa.Column("simulation_run_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("simulation_runs.id"), nullable=False),
        sa.Column("combined_mean", sa.Numeric(), nullable=False),
        sa.Column("combined_risk_reduction", sa.Numeric(), nullable=False),
        sa.Column("combined_cost", sa.Numeric(), nullable=False),
        sa.Column("combined_roi", sa.Numeric(), nullable=False),
        sa.Column("payback_period_months", sa.Numeric(), nullable=True),
    )

    op.create_table(
        "control_prioritisation",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column("assessment_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("assessments.id"), nullable=False),
        sa.Column("control_code", sa.String(100), nullable=False),
        sa.Column("sequence_order", sa.Integer(), nullable=False),
        sa.Column("planned_period", sa.String(20), nullable=True),
        sa.Column("notes", sa.String(1000), nullable=True),
    )

    # --- Reporting ---

    op.create_table(
        "reports",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column("assessment_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("assessments.id"), nullable=False),
        sa.Column("simulation_run_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("simulation_runs.id"), nullable=False),
        sa.Column("report_type", sa.String(50), nullable=False),
        sa.Column("generated_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("file_path", sa.String(500), nullable=False),
    )


def downgrade() -> None:
    # Reverse dependency order
    op.drop_table("reports")
    op.drop_table("control_prioritisation")
    op.drop_table("investment_bundle_results")
    op.drop_table("investment_bundle_controls")
    op.drop_table("investment_bundles")
    op.drop_table("control_roi_results")
    op.drop_table("simulation_scenario_results")
    op.drop_table("simulation_runs")
    op.drop_table("calibration_edit_log")
    op.drop_table("calibration_reviews")
    op.drop_table("calibrated_correlations")
    op.drop_table("calibrated_cascade_rules")
    op.drop_table("calibrated_scenarios")
    op.drop_table("incident_history")
    op.drop_table("assessment_control_responses")
    op.drop_table("assessment_risk_model_selections")
    op.drop_table("assessments")
    op.drop_table("correlation_defaults")
    op.drop_table("cascade_rule_defaults")
    op.drop_table("fair_mapping_rules")
    op.drop_table("controls")
    op.drop_table("risk_models")
    op.drop_table("knowledge_base_versions")
