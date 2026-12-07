from __future__ import annotations

from functools import lru_cache
from typing import Annotated, Literal

from pydantic import AliasChoices, Field, SecretStr
from pydantic_settings import BaseSettings, SettingsConfigDict

import untitled_python_project_1.auth.constants as ac


class AuthSettings(BaseSettings):
    model_config = SettingsConfigDict(
        case_sensitive=True,
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
        secrets_dir="/run/secrets",  # docker compose secrets are automatically stored there
    )

    jwt_alg: Annotated[Literal["HS256"], Field(alias="JWT_ALG")]
    jwt_iss: Annotated[
        str,
        Field(alias="JWT_ISS", min_length=ac.MIN_LEN_STR_CLAIM, max_length=ac.MAX_LEN_STR_CLAIM),
    ]
    jwt_aud: Annotated[
        str,
        Field(alias="JWT_AUD", min_length=ac.MIN_LEN_STR_CLAIM, max_length=ac.MAX_LEN_STR_CLAIM),
    ]
    jwt_access_token_expire_min: Annotated[int, Field(alias="JWT_ACCESS_TOKEN_EXPIRE_MIN", gt=0)]
    jwt_access_token_ws_expire_sec: Annotated[
        int, Field(alias="JWT_ACCESS_TOKEN_WS_EXPIRE_SEC", gt=0)
    ]

    refresh_token_expire_days: Annotated[int, Field(alias="REFRESH_TOKEN_EXPIRE_DAYS", gt=0)]
    refresh_token_grace_sec: Annotated[int, Field(alias="REFRESH_TOKEN_GRACE_SEC", ge=5)]

    secret: Annotated[
        SecretStr,
        Field(
            validation_alias=AliasChoices(
                "jwt-secret", "secret", "secret_key", "secret_jwt", "secret_jwt_secret"
            )
        ),
    ]

    @staticmethod
    @lru_cache
    def get_auth_settings() -> AuthSettings:
        return AuthSettings()  # type: ignore[]
