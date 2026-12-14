from __future__ import annotations

import os
from functools import lru_cache
from typing import Annotated, Literal

from pydantic import AliasChoices, Field, SecretStr
from pydantic_settings import BaseSettings, SettingsConfigDict


class GlobalSettings(BaseSettings):
    model_config = SettingsConfigDict(
        case_sensitive=True,
        env_file_encoding="utf-8",
        extra="ignore",
        secrets_dir=os.environ.get("APP_SECRETS_DIR", "/run/secrets"),
    )

    mode: Annotated[Literal["dev", "prod", "test"], Field(alias="MODE")]

    db_user: Annotated[str, Field(alias="DB_USER")]
    db_host: Annotated[str, Field(alias="DB_HOST")]
    db_port: Annotated[int, Field(alias="DB_PORT", ge=1, le=65535)]
    db_name: Annotated[str, Field(alias="DB_NAME")]

    fastapiuser_pswd: Annotated[
        SecretStr,
        Field(
            validation_alias=AliasChoices(
                "fastapiuser-password", "fastapiuser_pswd", "secret_fastapiuser_pswd"
            )
        ),
    ]

    redis_host: Annotated[str, Field(alias="REDIS_HOST")]
    redis_port: Annotated[int, Field(alias="REDIS_PORT", ge=1, le=65535)]
    redis_db_number: Annotated[int, Field(alias="REDIS_DB_NUMBER", ge=0, le=15)]

    redis_pswd: Annotated[
        SecretStr,
        Field(validation_alias=AliasChoices("redis-password", "redis_pswd", "secret_redis_pswd")),
    ]

    @property
    def get_db_url(self) -> str:
        return f"postgresql://{self.db_user}:{self.fastapiuser_pswd.get_secret_value()}@{self.db_host}:{self.db_port}/{self.db_name}"

    @property
    def get_db_url_psycopg_dialect(self) -> str:
        return f"postgresql+psycopg://{self.db_user}:{self.fastapiuser_pswd.get_secret_value()}@{self.db_host}:{self.db_port}/{self.db_name}"

    @property
    def get_db_url_psycopg_async_dialect(self) -> str:
        return f"postgresql+psycopg_async://{self.db_user}:{self.fastapiuser_pswd.get_secret_value()}@{self.db_host}:{self.db_port}/{self.db_name}"

    @property
    def get_redis_url(self) -> str:
        return f"redis://:{self.redis_pswd.get_secret_value()}@{self.redis_host}:{self.redis_port}/{self.redis_db_number}"

    @staticmethod
    @lru_cache
    def get_global_settings() -> GlobalSettings:
        return GlobalSettings()  # type: ignore[]
