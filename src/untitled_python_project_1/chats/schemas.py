import datetime as dt
from typing import Annotated, Self, TypedDict

from pydantic import UUID4, BaseModel, ConfigDict, Field, field_validator, model_validator

import untitled_python_project_1.chats.constants as cc
from untitled_python_project_1.chats.models import ChatType


class ChatIn(BaseModel):
    model_config = ConfigDict(extra="forbid")

    name: Annotated[str, Field(max_length=cc.MAX_LEN_CHAT_NAME)] | None
    type: ChatType

    @model_validator(mode="after")
    def group_chat_requires_name(self) -> Self:
        if (self.type == ChatType.GROUP) and ((self.name is None) or (not self.name.strip())):
            raise ValueError("Group chats must have a non-empty name")
        return self


class ChatUpdateIn(BaseModel):
    model_config = ConfigDict(extra="forbid")

    name: Annotated[str, Field(max_length=cc.MAX_LEN_CHAT_NAME)] | None


class ChatOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    cid: UUID4
    name: str | None
    type: ChatType
    created_at: dt.datetime


class ChatsUsersIn(BaseModel):
    model_config = ConfigDict(extra="forbid")

    cid: UUID4
    uid: UUID4


class ChatsUsersOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    cid: UUID4
    uid: UUID4
    joined_at: dt.datetime


class MessageIn(BaseModel):
    model_config = ConfigDict(extra="forbid")

    cid: UUID4
    uid: UUID4
    content: Annotated[str, Field(min_length=1, max_length=cc.MAX_LEN_MESSAGE_CONTENT)]

    @field_validator("content", mode="after")
    @classmethod
    def content_must_not_be_blank(cls, value: str) -> str:
        if not value.strip():
            raise ValueError("Message content cannot be blank")
        return value


class MessageUpdateIn(BaseModel):
    model_config = ConfigDict(extra="forbid")

    content: Annotated[str, Field(min_length=1, max_length=cc.MAX_LEN_MESSAGE_CONTENT)]

    @field_validator("content", mode="after")
    @classmethod
    def content_must_not_be_blank(cls, value: str) -> str:
        if not value.strip():
            raise ValueError("Message content cannot be blank")
        return value


class MessageOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    mid: int
    cid: UUID4
    uid: UUID4 | None
    content: Annotated[str, Field(min_length=1, max_length=cc.MAX_LEN_MESSAGE_CONTENT)]
    created_at: dt.datetime
    modified_at: dt.datetime | None


class ChatDBRow(TypedDict):
    cid: UUID4
    name: str | None
    type: ChatType
    created_at: dt.datetime


class ChatsUsersDBRow(TypedDict):
    cid: UUID4
    uid: UUID4
    joined_at: dt.datetime


class MessageDBRow(TypedDict):
    mid: int
    cid: UUID4
    uid: UUID4
    content: Annotated[str, Field(min_length=1, max_length=cc.MAX_LEN_MESSAGE_CONTENT)]
    created_at: dt.datetime
    modified_at: dt.datetime | None
