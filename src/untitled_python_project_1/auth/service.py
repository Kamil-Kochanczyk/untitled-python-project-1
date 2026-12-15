import datetime as dt
import secrets
import uuid
from typing import Literal

import jwt
from pydantic import UUID4, ValidationError
from sqlalchemy import select
from sqlalchemy.exc import MultipleResultsFound, NoResultFound
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

import untitled_python_project_1.auth.constants as ac
from untitled_python_project_1.auth.config import AuthSettings
from untitled_python_project_1.auth.exceptions import (
    InvalidCredentialsError,
    RefreshTokenReusedError,
    UnauthorizedError,
)
from untitled_python_project_1.auth.models import RefreshToken, SessionFamily
from untitled_python_project_1.auth.schemas import (
    AccessTokenOut,
    AccessTokenPayload,
    AccessTokenProvidedData,
    RefreshTokenVerificationInfo,
)
from untitled_python_project_1.auth.utils import (
    decrypt_refresh_token,
    encrypt_refresh_token,
    hash_token,
)
from untitled_python_project_1.users.exceptions import UserDeactivatedError
from untitled_python_project_1.users.models import User
from untitled_python_project_1.users.service import is_user_active


def create_access_token(data: AccessTokenProvidedData, *, for_websockets: bool = False) -> str:
    auth_settings = AuthSettings.get_auth_settings()
    now = dt.datetime.now(tz=dt.UTC)
    exp = (
        (now + dt.timedelta(seconds=auth_settings.jwt_access_token_ws_expire_sec))
        if for_websockets
        else (now + dt.timedelta(minutes=auth_settings.jwt_access_token_expire_min))
    )
    payload = AccessTokenPayload(
        sub=data.sub,
        iss=auth_settings.jwt_iss,
        aud=auth_settings.jwt_aud,
        iat=now,
        exp=exp,
        jti=uuid.uuid4(),
        type=("ws-access" if for_websockets else "access"),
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


def verify_access_token(
    encoded: str, expected_type: Literal["access", "ws-access"] = "access"
) -> AccessTokenPayload:
    auth_settings = AuthSettings.get_auth_settings()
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
        if claims["type"] != expected_type:
            raise InvalidCredentialsError
    except jwt.PyJWTError as exc:
        raise InvalidCredentialsError from exc
    try:
        return AccessTokenPayload.model_validate(claims)
    except ValidationError as ve:
        raise InvalidCredentialsError from ve


async def get_db_refresh_token(async_session: AsyncSession, refresh_token: str) -> RefreshToken:

    stmt = (
        select(RefreshToken)
        .where(RefreshToken.hashed_rt == hash_token(refresh_token))
        .options(selectinload(RefreshToken.session_family))
        .with_for_update()  # row locks the refresh token to prevent race conditions
    )
    result = await async_session.execute(stmt)

    try:
        db_refresh_token = result.scalars().one()
    except NoResultFound as nrf:
        raise InvalidCredentialsError from nrf
    except MultipleResultsFound as mrf:
        raise AssertionError(
            "Database column with unique constraint returned non-unique results"
        ) from mrf
    else:
        return db_refresh_token


async def create_refresh_token(
    async_session: AsyncSession,
    user_id: UUID4,
    *,
    session_family_id: UUID4 | None,
    commit: bool,
) -> str:

    auth_settings = AuthSettings.get_auth_settings()
    refresh_token = secrets.token_urlsafe(ac.NBYTES_REFRESH_TOKEN)
    db_refresh_token = RefreshToken(
        hashed_rt=hash_token(refresh_token),
        expires_at=dt.datetime.now(tz=dt.UTC)
        + dt.timedelta(days=auth_settings.refresh_token_expire_days),
    )

    if session_family_id is not None:
        session_family = await async_session.get(SessionFamily, session_family_id)
        if session_family is None:
            raise ValueError("Invalid session family id")
        db_refresh_token.sfid = session_family.sfid
        async_session.add(db_refresh_token)
    else:
        session_family = SessionFamily(uid=user_id, refresh_tokens=[db_refresh_token])
        async_session.add(session_family)

    if commit:
        await async_session.commit()

    return refresh_token


async def verify_refresh_token(
    async_session: AsyncSession, refresh_token: str, *, commit: bool
) -> RefreshTokenVerificationInfo:
    db_refresh_token = await get_db_refresh_token(async_session, refresh_token)

    is_active = await is_user_active(async_session, db_refresh_token.session_family.uid)

    if is_active is None:
        raise UnauthorizedError
    if not is_active:
        raise UserDeactivatedError(db_refresh_token.session_family.uid)

    is_expired = db_refresh_token.expires_at <= dt.datetime.now(tz=dt.UTC)
    is_revoked = db_refresh_token.session_family.is_revoked

    if is_expired or is_revoked:
        raise UnauthorizedError

    # region grace period
    auth_settings = AuthSettings.get_auth_settings()

    if db_refresh_token.used_at is not None:
        grace_period_tolerated = True
        now = dt.datetime.now(tz=dt.UTC)
        grace_period = dt.timedelta(seconds=auth_settings.refresh_token_grace_sec)
        if (now - db_refresh_token.used_at) >= grace_period:
            grace_period_tolerated = False
        raise RefreshTokenReusedError(
            uid=db_refresh_token.session_family.uid,
            grace_period_tolerated=grace_period_tolerated,
        )

    # don't allow this to be run by requests tolerated within grace period
    # otherwise, grace period can be extended indefinitely
    db_refresh_token.used_at = dt.datetime.now(tz=dt.UTC)
    # endregion

    # region no grace period
    # if db_refresh_token.used_at is not None:
    #     raise RefreshTokenReusedError

    # db_refresh_token.used_at = dt.datetime.now(tz=dt.UTC)
    # endregion

    if commit:
        await async_session.commit()

    return RefreshTokenVerificationInfo(
        sfid=db_refresh_token.sfid,
        uid=db_refresh_token.session_family.uid,
    )


async def revoke_session_family(
    async_session: AsyncSession, refresh_token: str, *, commit: bool
) -> None:
    db_refresh_token = await get_db_refresh_token(async_session, refresh_token)
    db_refresh_token.session_family.is_revoked = True
    if commit:
        await async_session.commit()


async def revoke_all_session_families_of_user(
    async_session: AsyncSession, uid: UUID4, *, commit: bool
) -> None:
    result = await async_session.execute(
        select(User)
        .where(User.uid == uid)
        .options(selectinload(User.session_families))
    )
    user = result.scalar_one_or_none()
    if user is None:
        raise UnauthorizedError
    for session_family in user.session_families:
        session_family.is_revoked = True
    if commit:
        await async_session.commit()


async def mark_successor(
    async_session: AsyncSession,
    parent_refresh_token: str,
    successor_refresh_token: str,
    *,
    commit: bool,
) -> None:
    db_parent = await get_db_refresh_token(async_session, parent_refresh_token)
    db_successor = await get_db_refresh_token(async_session, successor_refresh_token)
    db_parent.successor = db_successor
    db_parent.successor_encrypted = encrypt_refresh_token(successor_refresh_token)
    if commit:
        await async_session.commit()


async def get_successor(async_session: AsyncSession, parent_refresh_token: str) -> str | None:
    stmt = select(RefreshToken.successor_encrypted).where(
        RefreshToken.hashed_rt == hash_token(parent_refresh_token),
        RefreshToken.successor_id.is_not(None),
    )
    result = await async_session.execute(stmt)
    encrypted_token = result.scalar_one_or_none()
    if encrypted_token is None:
        return None
    return decrypt_refresh_token(encrypted_token)


async def refresh_tokens(
    async_session: AsyncSession, refresh_token: str
) -> tuple[AccessTokenOut, str]:

    exc: RefreshTokenReusedError | UnauthorizedError | None = None

    async with async_session.begin():
        try:
            info = await verify_refresh_token(async_session, refresh_token, commit=False)
            rotated_refresh_token = await create_refresh_token(
                async_session, info.uid, session_family_id=info.sfid, commit=False
            )
            await mark_successor(
                async_session,
                parent_refresh_token=refresh_token,
                successor_refresh_token=rotated_refresh_token,
                commit=False,
            )
            new_access_token = create_access_token(AccessTokenProvidedData(sub=info.uid))
            new_access_token_out = AccessTokenOut(access_token=new_access_token)
        except RefreshTokenReusedError as rtre:
            if rtre.grace_period_tolerated:
                potential_successor = await get_successor(
                    async_session, parent_refresh_token=refresh_token
                )
                if potential_successor is None:
                    raise RuntimeError(
                        "Reused refresh token has no successor assigned within valid grace period"
                    ) from rtre
                rotated_refresh_token = potential_successor
                new_access_token = create_access_token(AccessTokenProvidedData(sub=rtre.uid))
                new_access_token_out = AccessTokenOut(access_token=new_access_token)
            else:
                await revoke_all_session_families_of_user(async_session, rtre.uid, commit=False)
                exc = rtre
        except UserDeactivatedError as ude:
            await revoke_all_session_families_of_user(async_session, ude.uid, commit=False)
            exc = UnauthorizedError()
            exc.__cause__ = ude

    if exc is not None:
        raise exc

    return new_access_token_out, rotated_refresh_token
