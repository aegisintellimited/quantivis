"""knowledge_base_versions: add global FX assumption columns (QUAN-15)

Revision ID: 0006
Revises: 0005
Create Date: 2026-08-29

Structural change only -- no data is written by this migration, same
split as 0003's risk_model baseline columns: schema via Alembic, data
via a standalone seed script, kept apart deliberately.

fx_min/fx_ml/fx_max/base_fx live on KnowledgeBaseVersion, not
RiskModel or Assessment -- an FX rate is a global, organisation-
agnostic market fact (per QUAN-15's investigation, decision 3): it
isn't something an organisation's controls affect, and it isn't
scenario-specific the way TEF/Vulnerability/Loss Magnitude are. One
set of FX assumptions applies to every scenario in a given simulation
run, matching quantivis_core.simulation.run_simulation()'s own
signature (fx_min/fx_ml/fx_max/base_fx are top-level parameters, not
per-Scenario fields).

Nullable=True deliberately, same reasoning as 0003: the existing
"v1.0" KnowledgeBaseVersion row is already live with no values for
these columns, and backfilling via workbook-reading logic belongs in
a standalone script, not inside this migration.

These are "Reference Model v1" values (ADR-014's framing, applied here
too): Quantivis's own internally-authored starting assumption, sourced
from the same reference workbook's "FX Assumptions" sheet used
throughout this Knowledge Base -- not a live market feed, not
empirically validated across multiple organisations. See ADR-016.
"""
from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

revision: str = "0006"
down_revision: Union[str, None] = "0005"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column("knowledge_base_versions", sa.Column("fx_min", sa.Numeric(), nullable=True))
    op.add_column("knowledge_base_versions", sa.Column("fx_ml", sa.Numeric(), nullable=True))
    op.add_column("knowledge_base_versions", sa.Column("fx_max", sa.Numeric(), nullable=True))
    op.add_column("knowledge_base_versions", sa.Column("base_fx", sa.Numeric(), nullable=True))


def downgrade() -> None:
    op.drop_column("knowledge_base_versions", "base_fx")
    op.drop_column("knowledge_base_versions", "fx_max")
    op.drop_column("knowledge_base_versions", "fx_ml")
    op.drop_column("knowledge_base_versions", "fx_min")
