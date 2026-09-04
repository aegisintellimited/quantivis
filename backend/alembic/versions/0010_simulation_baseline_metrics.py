"""simulation baseline metrics (QUAN-53)

Revision ID: 0010
Revises: 0009
Create Date: 2026-09-04

Adds Reference Model v1 baseline summary metrics to simulation_runs
(baseline_eal_mean, baseline_eal_median, baseline_p95, baseline_p99)
and scenario-level baseline metrics to simulation_scenario_results
(baseline_mean, baseline_median, baseline_p95, baseline_p99).
All columns are nullable for backwards compatibility with historical runs.
"""
from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

revision: str = "0010"
down_revision: Union[str, None] = "0009"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    # --- simulation_runs ---
    op.add_column("simulation_runs", sa.Column("baseline_eal_mean", sa.Numeric(), nullable=True))
    op.add_column("simulation_runs", sa.Column("baseline_eal_median", sa.Numeric(), nullable=True))
    op.add_column("simulation_runs", sa.Column("baseline_p95", sa.Numeric(), nullable=True))
    op.add_column("simulation_runs", sa.Column("baseline_p99", sa.Numeric(), nullable=True))

    # --- simulation_scenario_results ---
    op.add_column("simulation_scenario_results", sa.Column("baseline_mean", sa.Numeric(), nullable=True))
    op.add_column("simulation_scenario_results", sa.Column("baseline_median", sa.Numeric(), nullable=True))
    op.add_column("simulation_scenario_results", sa.Column("baseline_p95", sa.Numeric(), nullable=True))
    op.add_column("simulation_scenario_results", sa.Column("baseline_p99", sa.Numeric(), nullable=True))


def downgrade() -> None:
    # --- simulation_scenario_results ---
    op.drop_column("simulation_scenario_results", "baseline_p99")
    op.drop_column("simulation_scenario_results", "baseline_p95")
    op.drop_column("simulation_scenario_results", "baseline_median")
    op.drop_column("simulation_scenario_results", "baseline_mean")

    # --- simulation_runs ---
    op.drop_column("simulation_runs", "baseline_p99")
    op.drop_column("simulation_runs", "baseline_p95")
    op.drop_column("simulation_runs", "baseline_eal_median")
    op.drop_column("simulation_runs", "baseline_eal_mean")
