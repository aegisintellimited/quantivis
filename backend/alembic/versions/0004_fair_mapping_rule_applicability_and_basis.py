"""fair_mapping_rule_applicability join table + FairMappingRule.basis (QUAN-13)

Revision ID: 0004
Revises: 0003
Create Date: 2026-08-27

Two independent additions, bundled in one migration because both were
approved together as Phase 2 of the same QUAN-13 applicability work:

1. fair_mapping_rule_applicability -- a join table recording which
   risk_models a fair_mapping_rules row applies to. Deliberately a join
   table, not a denormalized scenario column, since applicability is
   genuinely many-to-many (e.g. ransomware has 9 applicable controls;
   EDR alone applies to all 8 scenarios). Created EMPTY by this
   migration -- the 176 applicability rows implied by
   docs/fair_mapping_rules_final_v2.md's now-explicit "Applicable
   scenarios" lines are populated separately in Phase 3, not here.

   No knowledge_base_version_id column on this table: both
   fair_mapping_rule_id and risk_model_id already resolve to a KB
   version via their own FKs, and per the approved decision, consistency
   between the two is enforced at seed/verification-script level, not
   a database constraint -- matching existing precedent (e.g.
   CascadeRuleDefault's trigger/affected risk-model FKs aren't
   cross-checked against KB version at the DB layer either).

   ON DELETE CASCADE on both FKs: if a fair_mapping_rules row or a
   risk_models row is ever deleted, its applicability links have no
   meaningful orphaned state. This is the first table in this schema to
   use ON DELETE CASCADE -- existing FKs elsewhere (e.g.
   CascadeRuleDefault) don't specify it, but nothing about that
   precedent forbids it, and it's the correct behaviour for a pure
   join table.

2. FairMappingRule.basis -- classifies WHERE the applicability decision
   (not the adjustment_value) came from: "cited_research" (the
   scenario list traces directly to text already in
   fair_mapping_rules_final_v2.md) or "modelling_judgment" (the
   scenario list was decided by Oluleke on 2026-08-27 because the
   original document only described a general capability, not named
   scenarios). All 40 existing adjustment_values remain citation-backed
   regardless of this column's value -- this field describes the basis
   for the SCOPE decision, not the magnitude.

   Plain String, not a Postgres ENUM -- consistent with
   maturity_level/target_parameter/adjustment_type on this same table,
   all of which are unconstrained strings by design so the vocabulary
   can be extended without a migration. No CHECK constraint, matching
   that same precedent. Added nullable, backfilled by control_code,
   then tightened to NOT NULL in this same migration -- safe because
   the backfill is a deterministic classification of exactly the 10
   known control_codes already in the table, not an external-file read
   (unlike migration 0003's risk_model baselines, which needed a
   separate script for exactly that reason).

Backfill mapping (approved 2026-08-27):
  cited_research:     mfa, security_awareness_training,
                       offline_immutable_backups, edr
  modelling_judgment: pam, waf, siem, mdr, secure_email_gateway,
                       incident_response_plan

Nothing else on fair_mapping_rules (control_code, maturity_level,
target_parameter, adjustment_type, adjustment_value, rationale,
source_citation) is touched by this migration. No risk_models data is
touched. No quantivis_core change.
"""
from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "0004"
down_revision: Union[str, None] = "0003"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

CITED_RESEARCH_CONTROLS = (
    "mfa",
    "security_awareness_training",
    "offline_immutable_backups",
    "edr",
)
MODELLING_JUDGMENT_CONTROLS = (
    "pam",
    "waf",
    "siem",
    "mdr",
    "secure_email_gateway",
    "incident_response_plan",
)


def upgrade() -> None:
    op.create_table(
        "fair_mapping_rule_applicability",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column(
            "fair_mapping_rule_id", postgresql.UUID(as_uuid=True),
            sa.ForeignKey("fair_mapping_rules.id", ondelete="CASCADE"), nullable=False,
        ),
        sa.Column(
            "risk_model_id", postgresql.UUID(as_uuid=True),
            sa.ForeignKey("risk_models.id", ondelete="CASCADE"), nullable=False,
        ),
        sa.UniqueConstraint(
            "fair_mapping_rule_id", "risk_model_id",
            name="uq_fair_mapping_rule_applicability_rule_risk_model",
        ),
    )
    op.create_index(
        "ix_fair_mapping_rule_applicability_risk_model_id",
        "fair_mapping_rule_applicability",
        ["risk_model_id"],
    )

    op.add_column("fair_mapping_rules", sa.Column("basis", sa.String(30), nullable=True))

    conn = op.get_bind()
    conn.execute(
        sa.text("UPDATE fair_mapping_rules SET basis = 'cited_research' WHERE control_code IN :codes")
        .bindparams(sa.bindparam("codes", expanding=True)),
        {"codes": list(CITED_RESEARCH_CONTROLS)},
    )
    conn.execute(
        sa.text("UPDATE fair_mapping_rules SET basis = 'modelling_judgment' WHERE control_code IN :codes")
        .bindparams(sa.bindparam("codes", expanding=True)),
        {"codes": list(MODELLING_JUDGMENT_CONTROLS)},
    )

    op.alter_column("fair_mapping_rules", "basis", nullable=False)


def downgrade() -> None:
    op.alter_column("fair_mapping_rules", "basis", nullable=True)
    op.drop_column("fair_mapping_rules", "basis")
    op.drop_index("ix_fair_mapping_rule_applicability_risk_model_id", table_name="fair_mapping_rule_applicability")
    op.drop_table("fair_mapping_rule_applicability")
