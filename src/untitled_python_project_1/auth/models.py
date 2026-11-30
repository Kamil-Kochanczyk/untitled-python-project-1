import datetime as dt
import uuid
from typing import TYPE_CHECKING

from sqlalchemy import Boolean, DateTime, ForeignKey, String, Uuid, func
from sqlalchemy.orm import Mapped, mapped_column, relationship

import untitled_python_project_1.auth.constants as ac
from untitled_python_project_1.database import Base

if TYPE_CHECKING:
    from untitled_python_project_1.users.models import User


class SessionFamily(Base):
    __tablename__ = "session_families"
    __table_args__ = {"schema": "public"}  # noqa: RUF012

    sfid: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default=uuid.uuid4)

    uid: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("public.users.uid", ondelete="CASCADE"), index=True
    )

    # kills given user+device session in case of logout or refresh token reuse detection
    is_revoked: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)

    created_at: Mapped[dt.datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )

    # one-to-many -> one session family can have many refresh tokens
    refresh_tokens: Mapped[list["RefreshToken"]] = relationship(
        back_populates="session_family",
        lazy="raise_on_sql",
        cascade="all, delete-orphan",
        passive_deletes=True,  # prevent loading refresh tokens into memory when deleting session family
    )

    # one-to-many -> one user can have many session families
    user: Mapped["User"] = relationship(back_populates="session_families", lazy="raise_on_sql")


class RefreshToken(Base):
    __tablename__ = "refresh_tokens"
    __table_args__ = {"schema": "public"}  # noqa: RUF012

    rtid: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default=uuid.uuid4)

    # represents a login for a particular user from a particular device
    sfid: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("public.session_families.sfid", ondelete="CASCADE"), index=True
    )

    # hashed opaque random string
    hashed_rt: Mapped[str] = mapped_column(
        String(ac.MAX_LEN_HASHED_RT),
        nullable=False,
        unique=True,  # unique constraint automatically creates an index for faster lookups
    )

    # when minted
    created_at: Mapped[dt.datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )

    # used by cleanup job to delete expired refresh tokens
    expires_at: Mapped[dt.datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        index=True,  # faster lookups for cron jobs
    )

    # detects refresh token reuse
    # also needed for tolerating already used refresh tokens within a given grace period (for concurrent requests)
    used_at: Mapped[dt.datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)

    # one-to-many -> one session family can have many refresh tokens
    session_family: Mapped["SessionFamily"] = relationship(
        back_populates="refresh_tokens", lazy="raise_on_sql"
    )
