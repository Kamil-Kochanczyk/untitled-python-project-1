from typing import Annotated

from fastapi import Depends, HTTPException, status
from pydantic import UUID4
from sqlalchemy.ext.asyncio import AsyncSession

import untitled_python_project_1.users.service as us
from untitled_python_project_1.auth.dependencies import get_bearer_token, get_optional_bearer_token
from untitled_python_project_1.auth.exceptions import UnauthorizedError
from untitled_python_project_1.auth.service import verify_access_token
from untitled_python_project_1.dependencies import get_async_session
from untitled_python_project_1.users.exceptions import (
    EmailAlreadyExistsError,
    UserDeactivatedError,
    UsernameAlreadyExistsError,
    UserNotFoundError,
)
from untitled_python_project_1.users.schemas import UserIn, UserOptionalIn, UserOut


async def get_current_user(
    access_token: Annotated[str, Depends(get_bearer_token)],
    async_session: Annotated[AsyncSession, Depends(get_async_session)],
) -> UserOut:
    payload = verify_access_token(access_token)
    user = await us.get_user(async_session, payload.sub)
    if user is None:
        raise UserNotFoundError(payload.sub)
    if not user.is_active:
        raise UserDeactivatedError(user.uid)
    return user


async def get_optional_current_user(
    access_token: Annotated[str | None, Depends(get_optional_bearer_token)],
    async_session: Annotated[AsyncSession, Depends(get_async_session)],
) -> UserOut | None:
    if access_token is None:
        return None
    payload = verify_access_token(access_token)
    user = await us.get_user(async_session, payload.sub)
    if user is None:
        raise UserNotFoundError(payload.sub)
    if not user.is_active:
        raise UserDeactivatedError(user.uid)
    return user


async def get_user_by_uid(
    uid: UUID4,
    current_user: Annotated[UserOut, Depends(get_current_user)],
    async_session: Annotated[AsyncSession, Depends(get_async_session)],
) -> UserOut:
    if not us.is_friend_of(current_user.uid, uid):
        raise UnauthorizedError
    user = await us.get_user(async_session, uid)
    if user is None:
        raise UserNotFoundError(uid)
    return user


async def get_existing_uid(
    async_session: Annotated[AsyncSession, Depends(get_async_session)],
    uid: UUID4 | None = None,
) -> UUID4 | None:
    # provide default None value for uid
    # this doesn't make FastAPI go crazy if it can't find uid in the endpoint path
    if uid is None:
        return None
    uid_exists = await us.uid_exists(async_session, uid)
    return uid if uid_exists else None


async def get_user_with_valid_username(
    user_in: UserIn,
    async_session: Annotated[AsyncSession, Depends(get_async_session)],
    existing_uid: Annotated[UUID4 | None, Depends(get_existing_uid)],
) -> UserIn:
    username = user_in.username
    is_username_invalid = await us.is_username_taken(async_session, username, existing_uid)
    if is_username_invalid:
        raise UsernameAlreadyExistsError(username)
    return user_in


async def get_user_with_valid_email(
    user_in: Annotated[UserIn, Depends(get_user_with_valid_username)],
    async_session: Annotated[AsyncSession, Depends(get_async_session)],
    existing_uid: Annotated[UUID4 | None, Depends(get_existing_uid)],
) -> UserIn:
    email = user_in.email
    is_email_invalid = await us.is_email_taken(async_session, email, existing_uid)
    if is_email_invalid:
        raise EmailAlreadyExistsError(email)
    return user_in


async def get_user_with_valid_username_optional(
    user_optional_in: UserOptionalIn,
    async_session: Annotated[AsyncSession, Depends(get_async_session)],
    existing_uid: Annotated[UUID4 | None, Depends(get_existing_uid)],
) -> UserOptionalIn:
    username = user_optional_in.username
    if username is not None:
        is_username_invalid = await us.is_username_taken(async_session, username, existing_uid)
        if is_username_invalid:
            raise UsernameAlreadyExistsError(username)
    return user_optional_in


async def get_user_with_valid_email_optional(
    user_optional_in: Annotated[UserOptionalIn, Depends(get_user_with_valid_username_optional)],
    async_session: Annotated[AsyncSession, Depends(get_async_session)],
    existing_uid: Annotated[UUID4 | None, Depends(get_existing_uid)],
) -> UserOptionalIn:
    email = user_optional_in.email
    if email is not None:
        is_email_invalid = await us.is_email_taken(async_session, email, existing_uid)
        if is_email_invalid:
            raise EmailAlreadyExistsError(email)
    if all(v is None for v in user_optional_in.model_dump().values()):
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT, detail="No data provided"
        )
    return user_optional_in
