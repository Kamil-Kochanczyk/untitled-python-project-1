"""Add refresh token grace period columns

Revision ID: 9fba688c1a47
Revises: 33122850e073
Create Date: 2026-12-07 20:04:00.095602

"""

from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

# revision identifiers, used by Alembic.
revision: str = "9fba688c1a47"
down_revision: str | Sequence[str] | None = "33122850e073"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    """Upgrade schema."""
    op.add_column(
        "refresh_tokens", sa.Column("successor_id", sa.Uuid(), nullable=True), schema="public"
    )
    op.add_column(
        "refresh_tokens",
        sa.Column("successor_encrypted", sa.String(length=512), nullable=True),
        schema="public",
    )
    op.create_index(
        op.f("ix_public_refresh_tokens_used_at"),
        "refresh_tokens",
        ["used_at"],
        unique=False,
        schema="public",
    )
    op.create_unique_constraint(
        op.f("uq_refresh_tokens_successor_id"), "refresh_tokens", ["successor_id"], schema="public"
    )
    op.create_foreign_key(
        op.f("fk_refresh_tokens_successor_id_refresh_tokens"),
        "refresh_tokens",
        "refresh_tokens",
        ["successor_id"],
        ["rtid"],
        source_schema="public",
        referent_schema="public",
    )


def downgrade() -> None:
    """Downgrade schema."""
    op.drop_constraint(
        op.f("fk_refresh_tokens_successor_id_refresh_tokens"),
        "refresh_tokens",
        schema="public",
        type_="foreignkey",
    )
    op.drop_constraint(
        op.f("uq_refresh_tokens_successor_id"), "refresh_tokens", schema="public", type_="unique"
    )
    op.drop_index(
        op.f("ix_public_refresh_tokens_used_at"), table_name="refresh_tokens", schema="public"
    )
    op.drop_column("refresh_tokens", "successor_encrypted", schema="public")
    op.drop_column("refresh_tokens", "successor_id", schema="public")
