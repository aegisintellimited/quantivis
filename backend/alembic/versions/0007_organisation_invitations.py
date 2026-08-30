"""organisation_invitations table + unique constraint on organisation_memberships (QUAN-45)

Revision ID: 0007
Revises: 0006
Create Date: 2026-08-30

Two independent changes, deliberately in one migration since they're
part of the same feature and were reviewed together:

1. organisation_invitations -- new table. The invite/accept flow's own
   record: who was invited (email), what role they'll be granted, a
   SHA-256 hash of the invite token (never the raw token -- an invite
   token is server-generated, high-entropy random data, same category
   as an API key or password-reset token, not a human-chosen low-
   entropy secret, so a single fast one-way hash is the correct choice
   here, not bcrypt/passlib's deliberately-slow scheme used for
   User.hashed_password), who sent it, and when it expires/was
   accepted.

   role reuses the real, already-created Postgres "role" ENUM type
   (create_type=False) -- confirmed fresh against real Postgres before
   writing this migration that organisation_memberships.role already
   has exactly these 4 lowercase values under that type name. This is
   the exact Known Landmine (Postgres ENUM double-create) documented
   in CLAUDE.md; the fix is proven by that prior incident, not guessed
   here.

2. A real unique constraint on organisation_memberships(user_id,
   organisation_id) -- touches an already-applied table with real
   production data. Verified immediately before writing this migration
   (and re-verified immediately before applying it) that zero duplicate
   (user_id, organisation_id) pairs exist in real Postgres today, so
   this is safe to add against current data. Nothing in the schema
   enforced this before now; the invite-accept flow is the first code
   path that would otherwise be able to create a duplicate membership
   silently.
"""
from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "0007"
down_revision: Union[str, None] = "0006"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        "organisation_invitations",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column("organisation_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("organisations.id"), nullable=False),
        sa.Column("email", sa.String(320), nullable=False),
        sa.Column(
            "role",
            postgresql.ENUM("executive", "ciso", "risk_analyst", "administrator", name="role", create_type=False),
            nullable=False,
        ),
        sa.Column("token_hash", sa.String(64), nullable=False),
        sa.Column("invited_by", postgresql.UUID(as_uuid=True), sa.ForeignKey("users.id"), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("accepted_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("accepted_by", postgresql.UUID(as_uuid=True), sa.ForeignKey("users.id"), nullable=True),
    )
    op.create_index(
        "ix_organisation_invitations_token_hash", "organisation_invitations", ["token_hash"], unique=True
    )

    op.create_unique_constraint(
        "uq_organisation_memberships_user_org",
        "organisation_memberships",
        ["user_id", "organisation_id"],
    )


def downgrade() -> None:
    op.drop_constraint("uq_organisation_memberships_user_org", "organisation_memberships", type_="unique")
    op.drop_index("ix_organisation_invitations_token_hash", table_name="organisation_invitations")
    op.drop_table("organisation_invitations")
