"""simulation provenance (QUAN-71)

Revision ID: 0012
Revises: 0011
Create Date: 2026-09-12

Adds nullable provenance columns to simulation_runs for analytical reproducibility:
- input_state_fingerprint (SHA-256 hex digest of canonical analytical inputs)
- git_commit_sha (exact deployed Git commit SHA)
- contract_version (engine contract schema version)

Existing engine_version column (from 0002) is populated alongside these attributes.
Historical records retain NULL in all provenance fields.
"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa

revision: str = "0012"
down_revision: Union[str, None] = "0011"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column(
        "simulation_runs",
        sa.Column("input_state_fingerprint", sa.String(length=64), nullable=True),
    )
    op.add_column(
        "simulation_runs",
        sa.Column("git_commit_sha", sa.String(length=40), nullable=True),
    )
    op.add_column(
        "simulation_runs",
        sa.Column("contract_version", sa.String(length=32), nullable=True),
    )


def downgrade() -> None:
    op.drop_column("simulation_runs", "contract_version")
    op.drop_column("simulation_runs", "git_commit_sha")
    op.drop_column("simulation_runs", "input_state_fingerprint")
