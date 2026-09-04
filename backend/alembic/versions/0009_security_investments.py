"""security_investments table (QUAN-54)

Revision ID: 0009
Revises: 0008
Create Date: 2026-09-04

Establishes the foundational Security Investment data capability for
Quantivis to measure the financial value of a cybersecurity programme
(Programme Value = Delta EAL - Annualised Security Investment).

Associates granular investment line items with an Assessment, supporting
both actual organisational spend and reference/typical benchmark costs.
Distinguishes OPEX (with relevant expenditure period) and CAPEX (with
amortisation years). Explicit ISO 4217 currency.
"""
from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "0009"
down_revision: Union[str, None] = "0008"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        "security_investments",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column(
            "assessment_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("assessments.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("name", sa.String(255), nullable=False),
        sa.Column("category", sa.String(50), nullable=False),
        sa.Column("cost_type", sa.String(20), nullable=False),
        sa.Column("amount", sa.Numeric(precision=18, scale=2), nullable=False),
        sa.Column("currency", sa.String(3), nullable=False),
        sa.Column("period_start", sa.Date(), nullable=False),
        sa.Column("period_end", sa.Date(), nullable=True),
        sa.Column("amortisation_years", sa.Integer(), nullable=True),
        sa.Column("control_code", sa.String(100), nullable=True),
        sa.Column("is_reference_cost", sa.Boolean(), nullable=False, server_default=sa.false()),
        sa.Column("notes", sa.Text(), nullable=True),
        sa.Column(
            "created_by",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("users.id", ondelete="RESTRICT"),
            nullable=False,
        ),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_index(
        "ix_security_investments_assessment_id",
        "security_investments",
        ["assessment_id"],
    )
    op.create_index(
        "ix_security_investments_control_code",
        "security_investments",
        ["control_code"],
    )


def downgrade() -> None:
    op.drop_index("ix_security_investments_control_code", table_name="security_investments")
    op.drop_index("ix_security_investments_assessment_id", table_name="security_investments")
    op.drop_table("security_investments")
