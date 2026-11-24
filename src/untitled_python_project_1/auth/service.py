import datetime as dt
import uuid

import jwt
from pydantic import ValidationError

from untitled_python_project_1.auth.config import AuthSettings
from untitled_python_project_1.auth.exceptions import InvalidCredentialsError
from untitled_python_project_1.auth.schemas import AccessTokenPayload, AccessTokenProvidedData


def create_access_token(data: AccessTokenProvidedData) -> str:
    auth_settings = AuthSettings.get_global_settings()
    now = dt.datetime.now(tz=dt.UTC)
    payload = AccessTokenPayload(
        sub=data.sub,
        iss=auth_settings.jwt_iss,
        aud=auth_settings.jwt_aud,
        iat=now,
        exp=now + dt.timedelta(minutes=auth_settings.jwt_access_token_expire_min),
        jti=uuid.uuid4(),
        type="access",
    )
    strict_jwt = jwt.PyJWT(options={"enforce_minimum_key_length": True})
    try:
        return strict_jwt.encode(
            payload.model_dump(),
            auth_settings.secret.get_secret_value(),
            algorithm=auth_settings.jwt_alg,
        )
    except jwt.InvalidKeyError as ike:
        raise ValueError("Secret too short") from ike


def verify_access_token(encoded: str) -> AccessTokenPayload:
    auth_settings = AuthSettings.get_global_settings()
    strict_jwt = jwt.PyJWT(options={"enforce_minimum_key_length": True})
    try:
        claims = strict_jwt.decode(
            encoded,
            auth_settings.secret.get_secret_value(),
            algorithms=[auth_settings.jwt_alg],
            issuer=auth_settings.jwt_iss,
            audience=auth_settings.jwt_aud,
            options={
                "verify_signature": True,
                "verify_exp": True,
                "verify_iat": True,
                "verify_iss": True,
                "verify_aud": True,
                "verify_sub": True,
                "verify_jti": True,
                "strict_aud": True,
                "require": ["sub", "iss", "aud", "iat", "exp", "jti", "type"],
            },
        )
    except jwt.InvalidTokenError as ite:
        raise InvalidCredentialsError from ite
    try:
        return AccessTokenPayload.model_validate(claims)
    except ValidationError as ve:
        raise InvalidCredentialsError from ve
