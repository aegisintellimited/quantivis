"""RiskModel.baseline_confidence + calibration_applied_rules audit table (QUAN-13 Phase 4)

Revision ID: 0005
Revises: 0004
Create Date: 2026-08-28

Two schema-only additions, bundled per the approved Phase 4 proposal --
both surfaced during the same QUAN-13 planning pass, same reasoning
0004 used to bundle fair_mapping_rule_applicability + FairMappingRule.
basis. Unlike 0004's basis backfill (deterministic from data already in
the database), NEITHER addition here is backfilled by this migration:

1. RiskModel.baseline_confidence needs the same external workbook read
   (legacy.read_scenarios()) that migration 0003's 12 baseline_* columns
   needed -- that's why 0003 required a separate script
   (populate_risk_model_baselines.py) rather than an in-migration
   backfill, and the same reasoning applies here. String(50), nullable,
   matching CalibratedScenario.confidence's real type exactly (confirmed
   via \\d calibrated_scenarios against real Postgres before writing this
   migration). Populated by a separate, still-gated Phase 4b script.

2. calibration_applied_rules is created empty. It's an audit trail
   (which specific FairMappingRule row -- one particular maturity-level
   row per control, never all four -- contributed to a calibrated
   parameter, and whether the organisation's answer was explicit or
   defaulted), not a calibration factor: no residual_exposure_fraction/
   calibration_factor/blended_risk_score column exists or is intended.
   Populated only by calibration_engine.py itself (Phase 4c, separately
   gated), never by a seed/backfill script.

   assessment_id is included directly (not merely for convenience) --
   it mirrors the EXISTING, already-verified precedent of
   calibrated_cascade_rules and calibrated_correlations, both of which
   already carry a direct assessment_id FK alongside their
   calibrated_scenarios-referencing FKs, for the identical reasons this
   table needs it: assessment-scoped bulk delete during recalibration,
   and assessment-scoped Review Gate queries without an extra join hop.

   All three FKs use ON DELETE NO ACTION -- confirmed via direct
   inspection of the real schema that ALL 19 existing FKs across
   assessments/calibrated_scenarios/calibrated_cascade_rules/
   calibrated_correlations/calibration_reviews/calibration_edit_log are
   NO ACTION; fair_mapping_rule_applicability's ON DELETE CASCADE
   (migration 0004) is the one deliberate exception in this schema, for
   a live mapping table with no value once its rule/scenario is gone.
   calibration_applied_rules is the opposite case -- a historical audit
   record -- so NO ACTION is correct here too: it protects audit history
   from being silently destroyed if a KB rule were ever deleted (should
   never happen under ADR-011 immutability, but "shouldn't" isn't the
   same guarantee as "can't" at the DB level).

   NO ACTION does not block the approved delete-and-replace
   recalibration flow: because assessment_id is denormalized onto
   calibration_applied_rules, calibrated_cascade_rules, AND
   calibrated_correlations, all three can be deleted directly by
   assessment_id, independently of each other, before calibrated_
   scenarios itself is deleted -- no cascade is needed for the ordering
   to work.

   UNIQUE(calibrated_scenario_id, fair_mapping_rule_id): a given rule
   should never be recorded twice against the same calibrated scenario
   in one calibration run.

No knowledge_base_version_id column on calibration_applied_rules, same
reasoning as fair_mapping_rule_applicability (migration 0004):
fair_mapping_rule_id and calibrated_scenario_id (via risk_model_id) each
already resolve to a KB version through their own tables; cross-version
consistency is a verification-query concern, not a DB constraint.
"""
from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "0005"
down_revision: Union[str, None] = "0004"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column("risk_models", sa.Column("baseline_confidence", sa.String(50), nullable=True))

    op.create_table(
        "calibration_applied_rules",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column("assessment_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("assessments.id"), nullable=False),
        sa.Column(
            "calibrated_scenario_id", postgresql.UUID(as_uuid=True),
            sa.ForeignKey("calibrated_scenarios.id"), nullable=False,
        ),
        sa.Column(
            "fair_mapping_rule_id", postgresql.UUID(as_uuid=True),
            sa.ForeignKey("fair_mapping_rules.id"), nullable=False,
        ),
        sa.Column("answer_source", sa.String(30), nullable=False),
        sa.UniqueConstraint(
            "calibrated_scenario_id", "fair_mapping_rule_id",
            name="uq_calibration_applied_rules_scenario_rule",
        ),
    )
    op.create_index(
        "ix_calibration_applied_rules_assessment_id",
        "calibration_applied_rules", ["assessment_id"],
    )
    op.create_index(
        "ix_calibration_applied_rules_fair_mapping_rule_id",
        "calibration_applied_rules", ["fair_mapping_rule_id"],
    )


def downgrade() -> None:
    op.drop_index("ix_calibration_applied_rules_fair_mapping_rule_id", table_name="calibration_applied_rules")
    op.drop_index("ix_calibration_applied_rules_assessment_id", table_name="calibration_applied_rules")
    op.drop_table("calibration_applied_rules")
    op.drop_column("risk_models", "baseline_confidence")
