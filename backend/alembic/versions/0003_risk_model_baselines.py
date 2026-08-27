"""risk_models: add Reference Model v1 baseline FAIR columns (QUAN-13)

Revision ID: 0003
Revises: 0002
Create Date: 2026-08-27

Structural change only -- no data is written by this migration. The
values are populated separately (a standalone seed-script update, its
own gated step) by reading legacy-engine/Cyber_Loss_Model_fixed.xlsx via
the already-verified read_scenarios() function -- the same reuse-not-
reimplement pattern already used for cascade_rule_defaults/
correlation_defaults, so this doesn't reintroduce the QUAN-30/31/34 row-
alignment bug class at the DB layer a second time.

All new columns are nullable=True deliberately: the 8 existing
risk_models rows are already live in Postgres with no values for these
columns, and a NOT NULL column added against a populated table requires
either a default or an in-migration backfill. Backfilling via Excel-
reading logic inside an Alembic migration would mix a structural change
with a data operation -- kept separate on purpose, matching how this
project has kept schema (Alembic) and data (standalone seed scripts)
apart everywhere else. Tightening to NOT NULL once populated is a
possible future migration, not part of this one.

These are "Reference Model v1" (QUAN-13 design investigation, Section E):
Quantivis's own internally-authored starting assumption, sourced from
one validated historical calibration exercise -- not an industry
benchmark, not empirically validated across multiple organisations. To
be replaced or supplemented as real evidence accumulates.
"""
from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

revision: str = "0003"
down_revision: Union[str, None] = "0002"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column("risk_models", sa.Column("baseline_tef_min", sa.Numeric(), nullable=True))
    op.add_column("risk_models", sa.Column("baseline_tef_ml", sa.Numeric(), nullable=True))
    op.add_column("risk_models", sa.Column("baseline_tef_max", sa.Numeric(), nullable=True))
    op.add_column("risk_models", sa.Column("baseline_vulnerability", sa.Numeric(), nullable=True))
    op.add_column("risk_models", sa.Column("baseline_primary_loss_min", sa.Numeric(), nullable=True))
    op.add_column("risk_models", sa.Column("baseline_primary_loss_ml", sa.Numeric(), nullable=True))
    op.add_column("risk_models", sa.Column("baseline_primary_loss_max", sa.Numeric(), nullable=True))
    op.add_column("risk_models", sa.Column("baseline_fx_share", sa.Numeric(), nullable=True))
    op.add_column("risk_models", sa.Column("baseline_secondary_probability", sa.Numeric(), nullable=True))
    op.add_column("risk_models", sa.Column("baseline_secondary_loss_min", sa.Numeric(), nullable=True))
    op.add_column("risk_models", sa.Column("baseline_secondary_loss_ml", sa.Numeric(), nullable=True))
    op.add_column("risk_models", sa.Column("baseline_secondary_loss_max", sa.Numeric(), nullable=True))


def downgrade() -> None:
    op.drop_column("risk_models", "baseline_secondary_loss_max")
    op.drop_column("risk_models", "baseline_secondary_loss_ml")
    op.drop_column("risk_models", "baseline_secondary_loss_min")
    op.drop_column("risk_models", "baseline_secondary_probability")
    op.drop_column("risk_models", "baseline_fx_share")
    op.drop_column("risk_models", "baseline_primary_loss_max")
    op.drop_column("risk_models", "baseline_primary_loss_ml")
    op.drop_column("risk_models", "baseline_primary_loss_min")
    op.drop_column("risk_models", "baseline_vulnerability")
    op.drop_column("risk_models", "baseline_tef_max")
    op.drop_column("risk_models", "baseline_tef_ml")
    op.drop_column("risk_models", "baseline_tef_min")
