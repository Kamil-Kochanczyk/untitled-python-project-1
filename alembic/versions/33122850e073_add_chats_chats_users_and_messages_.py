"""Add chats, chats_users and messages tables

Revision ID: 33122850e073
Revises: aec98424f1ab
Create Date: 2026-12-04 00:00:55.330263

"""

from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

revision: str = "33122850e073"
down_revision: str | Sequence[str] | None = "aec98424f1ab"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    """Upgrade schema."""
    op.create_table(
        "chats",
        sa.Column("cid", sa.Uuid(), nullable=False),
        sa.Column("name", sa.String(length=256), nullable=True),
        sa.Column("type", sa.Enum("direct", "group", name="chat_type_enum"), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.CheckConstraint(
            "type != 'group' OR (name IS NOT NULL AND length(trim(name))>0)",
            name=op.f("ck_chats_group_chat_name_non_empty"),
        ),
        sa.PrimaryKeyConstraint("cid", name=op.f("pk_chats")),
        schema="public",
    )
    op.create_table(
        "chats_users",
        sa.Column("cid", sa.Uuid(), nullable=False),
        sa.Column("uid", sa.Uuid(), nullable=False),
        sa.Column(
            "joined_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False
        ),
        sa.ForeignKeyConstraint(
            ["cid"], ["public.chats.cid"], name=op.f("fk_chats_users_cid_chats"), ondelete="CASCADE"
        ),
        sa.ForeignKeyConstraint(
            ["uid"], ["public.users.uid"], name=op.f("fk_chats_users_uid_users"), ondelete="CASCADE"
        ),
        sa.PrimaryKeyConstraint("cid", "uid", name=op.f("pk_chats_users")),
        schema="public",
    )
    op.create_index(
        op.f("ix_public_chats_users_uid"), "chats_users", ["uid"], unique=False, schema="public"
    )
    op.create_table(
        "messages",
        sa.Column("mid", sa.BigInteger(), sa.Identity(always=True), nullable=False),
        sa.Column("cid", sa.Uuid(), nullable=False),
        sa.Column("uid", sa.Uuid(), nullable=True),
        sa.Column("content", sa.String(length=3000), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column("modified_at", sa.DateTime(timezone=True), nullable=True),
        sa.CheckConstraint(
            "length(trim(content))>0", name=op.f("ck_messages_message_content_non_empty")
        ),
        sa.ForeignKeyConstraint(
            ["cid"], ["public.chats.cid"], name=op.f("fk_messages_cid_chats"), ondelete="CASCADE"
        ),
        sa.ForeignKeyConstraint(
            ["uid"], ["public.users.uid"], name=op.f("fk_messages_uid_users"), ondelete="SET NULL"
        ),
        sa.PrimaryKeyConstraint("mid", name=op.f("pk_messages")),
        schema="public",
    )
    op.create_index(
        "ix_messages_cid_created_at",
        "messages",
        ["cid", "created_at"],
        unique=False,
        schema="public",
    )
    op.create_index(
        op.f("ix_public_messages_uid"), "messages", ["uid"], unique=False, schema="public"
    )


def downgrade() -> None:
    """Downgrade schema."""
    op.drop_index(op.f("ix_public_messages_uid"), table_name="messages", schema="public")
    op.drop_index("ix_messages_cid_created_at", table_name="messages", schema="public")
    op.drop_table("messages", schema="public")
    op.drop_index(op.f("ix_public_chats_users_uid"), table_name="chats_users", schema="public")
    op.drop_table("chats_users", schema="public")
    op.drop_table("chats", schema="public")
    op.execute("DROP TYPE public.chat_type_enum")
