from typing import Annotated, Any, Literal, Self

from pydantic import (
    UUID4,
    AwareDatetime,
    BaseModel,
    ConfigDict,
    EmailStr,
    Field,
    SecretStr,
    field_serializer,
    model_validator,
)

import untitled_python_project_1.auth.constants as ac


class AccessTokenProvidedData(BaseModel):
    sub: UUID4


class AccessTokenPayload(BaseModel):
    sub: UUID4
    iss: Annotated[str, Field(min_length=ac.MIN_LEN_STR_CLAIM, max_length=ac.MAX_LEN_STR_CLAIM)]
    aud: Annotated[str, Field(min_length=ac.MIN_LEN_STR_CLAIM, max_length=ac.MAX_LEN_STR_CLAIM)]
    iat: AwareDatetime
    exp: AwareDatetime
    jti: UUID4
    type: Literal["access", "ws-access"]

    @field_serializer("sub", "jti", mode="plain")
    def jti_str(self, value: Any) -> Any:
        return str(value)


class AccessTokenOut(BaseModel):
    access_token: str
    type: str = "bearer"


class RefreshTokenVerificationInfo(BaseModel):
    sfid: UUID4
    uid: UUID4


class LogInFormData(BaseModel):
    model_config = ConfigDict(extra="forbid")

    username: str | None = None
    email: EmailStr | None = None
    password: SecretStr

    @model_validator(mode="after")
    def ensure_username_or_email(self) -> Self:
        if self.username is None and self.email is None:
            raise ValueError("Either username or email must be provided")
        return self
