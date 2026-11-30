"""Init users, refresh tokens and session families

Revision ID: 9fc7ac9a9353
Revises:
Create Date: 2026-11-30 22:18:08.389731

"""

from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

# revision identifiers, used by Alembic.
revision: str = "9fc7ac9a9353"
down_revision: str | Sequence[str] | None = None
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    """Upgrade schema."""
    op.create_table(
        "users",
        sa.Column("uid", sa.Uuid(), nullable=False),
        sa.Column("first_name", sa.String(length=128), nullable=False),
        sa.Column("surname", sa.String(length=256), nullable=False),
        sa.Column("username", sa.String(length=128), nullable=False),
        sa.Column("email", sa.String(length=128), nullable=False),
        sa.Column("hashed_password", sa.String(length=128), nullable=False),
        sa.Column("is_active", sa.Boolean(), nullable=False),
        sa.Column(
            "created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False
        ),
        sa.Column(
            "modified_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False
        ),
        sa.PrimaryKeyConstraint("uid", name="pk_users"),
        sa.UniqueConstraint("email", name="uq_users_email"),
        sa.UniqueConstraint("username", name="uq_users_username"),
        schema="public",
    )
    op.create_table(
        "session_families",
        sa.Column("sfid", sa.Uuid(), nullable=False),
        sa.Column("uid", sa.Uuid(), nullable=False),
        sa.Column("is_revoked", sa.Boolean(), nullable=False),
        sa.Column(
            "created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False
        ),
        sa.PrimaryKeyConstraint("sfid", name="pk_session_families"),
        sa.ForeignKeyConstraint(
            ["uid"],
            ["public.users.uid"],
            name="fk_session_families_uid_users",
            ondelete="CASCADE",
        ),
        schema="public",
    )
    op.create_table(
        "refresh_tokens",
        sa.Column("rtid", sa.Uuid(), nullable=False),
        sa.Column("sfid", sa.Uuid(), nullable=False),
        sa.Column("hashed_rt", sa.String(length=128), nullable=False),
        sa.Column(
            "created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False
        ),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("used_at", sa.DateTime(timezone=True), nullable=True),
        sa.PrimaryKeyConstraint("rtid", name="pk_refresh_tokens"),
        sa.UniqueConstraint("hashed_rt", name="uq_refresh_tokens_hashed_rt"),
        sa.ForeignKeyConstraint(
            ["sfid"],
            ["public.session_families.sfid"],
            name="fk_refresh_tokens_sfid_session_families",
            ondelete="CASCADE",
        ),
        schema="public",
    )
    op.create_index("ix_public_session_families_uid", "session_families", ["uid"], schema="public")
    op.create_index(
        "ix_public_refresh_tokens_expires_at", "refresh_tokens", ["expires_at"], schema="public"
    )
    op.create_index("ix_public_refresh_tokens_sfid", "refresh_tokens", ["sfid"], schema="public")


def downgrade() -> None:
    """Downgrade schema."""
    op.drop_index("ix_public_refresh_tokens_sfid", table_name="refresh_tokens", schema="public")
    op.drop_index(
        "ix_public_refresh_tokens_expires_at", table_name="refresh_tokens", schema="public"
    )
    op.drop_index("ix_public_session_families_uid", table_name="session_families", schema="public")
    op.drop_table("refresh_tokens", schema="public")
    op.drop_table("session_families", schema="public")
    op.drop_table("users", schema="public")
