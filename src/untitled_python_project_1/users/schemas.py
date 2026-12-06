import datetime as dt
from typing import Annotated, Any, Self, TypedDict

from pydantic import (
    UUID4,
    BaseModel,
    ConfigDict,
    EmailStr,
    Field,
    SecretStr,
    field_serializer,
    field_validator,
    model_validator,
)

import untitled_python_project_1.users.constants as uc
from untitled_python_project_1.users.utils import check_if_password_strong


class UserBase(BaseModel):
    username: Annotated[
        str,
        Field(
            min_length=uc.MIN_LEN,
            max_length=uc.MAX_LEN_USERNAME,
            pattern=r"^[A-Za-z0-9-_]+$",
        ),
    ]
    email: EmailStr


class UserIn(UserBase):
    password: SecretStr

    @field_validator("password", mode="after")
    @classmethod
    def validate_password_strength(cls, value: SecretStr) -> SecretStr:
        if not check_if_password_strong(value):
            raise ValueError(uc.WEAK_PASSWORD_MESSAGE)
        return value


class UserOut(UserBase):
    model_config = ConfigDict(from_attributes=True)

    uid: UUID4
    is_active: bool
    created_at: dt.datetime
    modified_at: dt.datetime

    @field_serializer("created_at", "modified_at", mode="plain", when_used="json")
    def isoformat_timestamps(self, value: Any) -> Any:
        if isinstance(value, dt.datetime):
            return value.isoformat()
        return value


class UserOptionalIn(BaseModel):
    model_config = ConfigDict(extra="forbid")

    username: (
        Annotated[
            str,
            Field(
                min_length=uc.MIN_LEN,
                max_length=uc.MAX_LEN_USERNAME,
                pattern=r"^[A-Za-z0-9-_]+$",
            ),
        ]
        | None
    ) = None
    email: EmailStr | None = None
    password: SecretStr | None = None

    @field_validator("password", mode="after")
    @classmethod
    def validate_password_strength(cls, value: SecretStr | None) -> SecretStr | None:
        if (value is not None) and (not check_if_password_strong(value)):
            raise ValueError(uc.WEAK_PASSWORD_MESSAGE)
        return value


class WebSocketUserWrapper(BaseModel):
    user_out: UserOut | None
    status: Annotated[int, Field(ge=1000, le=1015)] | None
    reason: str | None

    @model_validator(mode="after")
    def ensure_consistency(self) -> Self:
        if (self.user_out is None) and ((not self.status) or (not self.reason)):
            raise ValueError(
                "Missing required fields: for none user out both status and reason are required"
            )
        if (self.user_out is not None) and (self.status or self.reason):
            raise ValueError(
                "Unnecessary fields: status and reason should be omitted for non-none user out"
            )
        return self


class UserProvidedData(TypedDict):
    username: Annotated[
        str,
        Field(
            min_length=uc.MIN_LEN,
            max_length=uc.MAX_LEN_USERNAME,
            pattern=r"^[A-Za-z0-9-_]+$",
        ),
    ]
    email: EmailStr
    hashed_password: str


class UserGeneratedData(TypedDict):
    uid: UUID4
    is_active: bool
    created_at: dt.datetime
    modified_at: dt.datetime


class UserDBRow(TypedDict):
    uid: UUID4
    username: Annotated[
        str,
        Field(
            min_length=uc.MIN_LEN,
            max_length=uc.MAX_LEN_USERNAME,
            pattern=r"^[A-Za-z0-9-_]+$",
        ),
    ]
    email: EmailStr
    hashed_password: str
    is_active: bool
    created_at: dt.datetime
    modified_at: dt.datetime


class UserOptionalProvidedData(TypedDict):
    username: (
        Annotated[
            str,
            Field(
                min_length=uc.MIN_LEN,
                max_length=uc.MAX_LEN_USERNAME,
                pattern=r"^[A-Za-z0-9-_]+$",
            ),
        ]
        | None
    )
    email: EmailStr | None
    hashed_password: str | None
