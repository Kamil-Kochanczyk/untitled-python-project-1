import datetime as dt
import uuid
from enum import StrEnum, unique
from typing import TYPE_CHECKING

from sqlalchemy import (
    BigInteger,
    CheckConstraint,
    DateTime,
    ForeignKey,
    Identity,
    Index,
    String,
    Uuid,
    func,
)
from sqlalchemy import Enum as SQLEnum
from sqlalchemy.orm import Mapped, mapped_column, relationship

import untitled_python_project_1.chats.constants as cc
from untitled_python_project_1.database import Base

if TYPE_CHECKING:
    from untitled_python_project_1.users.models import User


@unique
class ChatType(StrEnum):
    DIRECT = "direct"
    GROUP = "group"


class Chat(Base):
    __tablename__ = "chats"
    __table_args__ = (
        CheckConstraint(
            "type != 'group' OR (name IS NOT NULL AND length(trim(name))>0)",
            name="group_chat_name_non_empty",  # naming conventions need the check constraint name
        ),
        {"schema": "public"},
    )

    cid: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default=uuid.uuid4)
    name: Mapped[str | None] = mapped_column(String(cc.MAX_LEN_CHAT_NAME), nullable=True)
    type: Mapped[ChatType] = mapped_column(
        SQLEnum(
            ChatType,
            name="chat_type_enum",  # postgresql name, helpful for migrations
            values_callable=lambda enum_type: [
                elem.value for elem in enum_type
            ],  # use enum values (lowercase) instead of enum names (uppercase)
        ),
        nullable=False,
    )
    created_at: Mapped[dt.datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )

    # one-to-many -> one chat can have many chats-users
    chats_users: Mapped[list["ChatsUsers"]] = relationship(
        back_populates="chat",
        lazy="raise_on_sql",
        cascade="all, delete-orphan",
        passive_deletes=True,  # prevent loading chats-users into memory when deleting chat
    )

    # one-to-many -> one chat can have many messages
    messages: Mapped[list["Message"]] = relationship(
        back_populates="chat",
        lazy="raise_on_sql",
        cascade="all, delete-orphan",
        passive_deletes=True,  # prevent loading messages into memory when deleting chat
    )


class ChatsUsers(Base):
    __tablename__ = "chats_users"
    __table_args__ = {"schema": "public"}  # noqa: RUF012

    # composite primary key: (cid, uid)
    # index is created for (cid, uid) -> lookups are fast for cid alone and for (cid, uid) pairs
    # but uid alone is scattered among different cid values because index is sorted by cid
    # e.g. (cid1, uid1), (cid1, uid4), (cid2, uid1), (cid3, uid2), etc.
    # this is why a separate index is needed for uid

    cid: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("public.chats.cid", ondelete="CASCADE"), primary_key=True
    )
    uid: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("public.users.uid", ondelete="CASCADE"), index=True, primary_key=True
    )

    joined_at: Mapped[dt.datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )

    # one-to-many -> one chat can have many chats-users (chats have many users)
    chat: Mapped["Chat"] = relationship(back_populates="chats_users", lazy="raise_on_sql")

    # one-to-many -> one user can have many chats-users (users belong to many chats)
    user: Mapped["User"] = relationship(back_populates="chats_users", lazy="raise_on_sql")


class Message(Base):
    __tablename__ = "messages"
    __table_args__ = (
        CheckConstraint(
            "length(trim(content))>0",
            name="message_content_non_empty",  # naming conventions need the check constraint name
        ),
        Index("ix_messages_cid_created_at", "cid", "created_at"),
        {"schema": "public"},
    )

    # big int instead of uuid allegedly better for long, append-only tables
    mid: Mapped[int] = mapped_column(BigInteger, Identity(always=True), primary_key=True)

    # deleting a chat deletes its messages
    cid: Mapped[uuid.UUID] = mapped_column(ForeignKey("public.chats.cid", ondelete="CASCADE"))

    # deleting a user doesn't delete its messages
    uid: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("public.users.uid", ondelete="SET NULL"), index=True
    )

    # the verification of (cid, uid) must be done at the application level
    # to ensure the message belongs to the correct chat and to the user assigned to that chat
    # at the database level it could be done with composite foreign key (cid, uid) on ChatsUsers table
    # but this approach caused some design issues, so it was replaced with current approach

    content: Mapped[str] = mapped_column(String(cc.MAX_LEN_MESSAGE_CONTENT), nullable=False)

    created_at: Mapped[dt.datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )

    modified_at: Mapped[dt.datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True, onupdate=func.now()
    )

    # one-to-many -> one chat can have many messages
    chat: Mapped["Chat"] = relationship(
        back_populates="messages",
        lazy="raise_on_sql",
    )

    # one-to-many -> one user can have many messages
    user: Mapped["User | None"] = relationship(back_populates="messages", lazy="raise_on_sql")
