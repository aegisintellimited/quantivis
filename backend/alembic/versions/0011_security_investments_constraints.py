"""security_investments constraints (QUAN-54)

Revision ID: 0011
Revises: 0010
Create Date: 2026-09-04

Adds database-level CHECK constraints to the security_investments table
created by preceding migrations:
- amount must be strictly positive (amount > 0)
- cost_type must be 'OPEX' or 'CAPEX'
- category must be one of the five approved categories
- currency must be a 3-character ISO 4217 code
"""
from typing import Sequence, Union

from alembic import op

revision: str = "0011"
down_revision: Union[str, None] = "0010"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_check_constraint(
        "ck_security_investments_amount_positive",
        "security_investments",
        "amount > 0",
    )
    op.create_check_constraint(
        "ck_security_investments_cost_type_valid",
        "security_investments",
        "cost_type IN ('OPEX', 'CAPEX')",
    )
    op.create_check_constraint(
        "ck_security_investments_category_valid",
        "security_investments",
        "category IN ('product_licence', 'internal_headcount', 'mssp', 'professional_services', 'infrastructure')",
    )
    op.create_check_constraint(
        "ck_security_investments_currency_length",
        "security_investments",
        "length(currency) = 3",
    )


def downgrade() -> None:
    op.drop_constraint(
        "ck_security_investments_currency_length",
        "security_investments",
        type_="check",
    )
    op.drop_constraint(
        "ck_security_investments_category_valid",
        "security_investments",
        type_="check",
    )
    op.drop_constraint(
        "ck_security_investments_cost_type_valid",
        "security_investments",
        type_="check",
    )
    op.drop_constraint(
        "ck_security_investments_amount_positive",
        "security_investments",
        type_="check",
    )
