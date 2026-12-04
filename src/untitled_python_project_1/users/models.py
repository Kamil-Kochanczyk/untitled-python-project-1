import datetime as dt
import uuid
from typing import TYPE_CHECKING

from sqlalchemy import Boolean, DateTime, String, Uuid, func
from sqlalchemy.orm import Mapped, mapped_column, relationship

import untitled_python_project_1.users.constants as uc
from untitled_python_project_1.database import Base

if TYPE_CHECKING:
    from untitled_python_project_1.auth.models import SessionFamily
    from untitled_python_project_1.chats.models import ChatsUsers, Message


class User(Base):
    __tablename__ = "users"
    __table_args__ = {"schema": "public"}  # noqa: RUF012

    uid: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default=uuid.uuid4)
    username: Mapped[str] = mapped_column(String(uc.MAX_LEN_USERNAME), nullable=False, unique=True)
    email: Mapped[str] = mapped_column(String(uc.MAX_LEN_EMAIL), nullable=False, unique=True)
    hashed_password: Mapped[str] = mapped_column(String(uc.MAX_LEN_HASHED_PASSWORD), nullable=False)
    is_active: Mapped[bool] = mapped_column(Boolean, nullable=False)

    created_at: Mapped[dt.datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )

    modified_at: Mapped[dt.datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        server_default=func.now(),
        onupdate=func.now(),
    )

    # one-to-many -> one user can have many session families
    session_families: Mapped[list["SessionFamily"]] = relationship(
        back_populates="user",
        lazy="raise_on_sql",
        cascade="all, delete-orphan",
        passive_deletes=True,  # don't load session families to mark them for deletion, they'll be handled by database's "ON DELETE CASCADE"
    )

    # one-to-many -> one user can have many chats-users
    chats_users: Mapped[list["ChatsUsers"]] = relationship(
        back_populates="user",
        lazy="raise_on_sql",
        cascade="all, delete-orphan",
        passive_deletes=True,  # prevent loading chats-users into memory when deleting user
    )

    # one-to-many -> one user can have many messages
    messages: Mapped[list["Message"]] = relationship(
        back_populates="user",
        lazy="raise_on_sql",
    )

    def __repr__(self) -> str:
        return f"User(uid={self.uid!r}, username={self.username!r}, email={self.email!r})"
