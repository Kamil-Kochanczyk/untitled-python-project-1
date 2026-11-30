"""Drop first name and surname columns

Revision ID: aec98424f1ab
Revises: 9fc7ac9a9353
Create Date: 2026-11-30 22:32:07.957277

"""

from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

# revision identifiers, used by Alembic.
revision: str = "aec98424f1ab"
down_revision: str | Sequence[str] | None = "9fc7ac9a9353"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    """Upgrade schema."""
    op.drop_column("users", "first_name")
    op.drop_column("users", "surname")


def downgrade() -> None:
    """Downgrade schema."""
    op.add_column(
        "users",
        sa.Column(
            "first_name", sa.String(length=128), nullable=False, server_default=sa.text("''")
        ),
    )
    op.add_column(
        "users",
        sa.Column("surname", sa.String(length=256), nullable=False, server_default=sa.text("''")),
    )
