from contextlib import suppress
from typing import Annotated

from fastapi import APIRouter, Cookie, Depends, Response, status
from sqlalchemy.ext.asyncio import AsyncSession

import untitled_python_project_1.auth.constants as ac
from untitled_python_project_1.auth.exceptions import (
    InvalidCredentialsError,
    LogInInvalidError,
    UnauthorizedError,
)
from untitled_python_project_1.auth.schemas import (
    AccessTokenOut,
    AccessTokenProvidedData,
    LogInFormData,
)
from untitled_python_project_1.auth.service import (
    create_access_token,
    create_refresh_token,
    refresh_tokens,
    revoke_session_family,
)
from untitled_python_project_1.auth.utils import (
    delete_refresh_token_cookie,
    set_refresh_token_cookie,
)
from untitled_python_project_1.dependencies import get_async_session
from untitled_python_project_1.users.dependencies import get_current_user
from untitled_python_project_1.users.exceptions import UserDeactivatedError
from untitled_python_project_1.users.schemas import UserOut
from untitled_python_project_1.users.service import (
    check_user_password,
    get_user_by_username_or_email,
)

type AsyncSessionDep = Annotated[AsyncSession, Depends(get_async_session)]

router = APIRouter(prefix="/auth", tags=["Auth"])


@router.post("/login")
async def login(
    login_data: LogInFormData, async_session: AsyncSessionDep, response: Response
) -> AccessTokenOut:
    username = login_data.username
    email = login_data.email
    if username is not None:
        user = await get_user_by_username_or_email(async_session, username, mode="username")
    elif email is not None:
        user = await get_user_by_username_or_email(async_session, email, mode="email")
    else:
        raise AssertionError("Username and email in login form are both None")
    if user is None:
        raise LogInInvalidError
    if not user.is_active:
        raise UserDeactivatedError(user.uid)
    if not (
        await check_user_password(async_session, user.uid, login_data.password.get_secret_value())
    ):
        raise LogInInvalidError
    access_token = create_access_token(AccessTokenProvidedData(sub=user.uid))
    access_token_out = AccessTokenOut(access_token=access_token)
    refresh_token = await create_refresh_token(
        async_session, user.uid, session_family_id=None, commit=True
    )
    set_refresh_token_cookie(response, refresh_token)
    return access_token_out


@router.post("/refresh")
async def refresh(
    async_session: AsyncSessionDep,
    response: Response,
    refresh_token: Annotated[str | None, Cookie(alias=ac.RT_COOKIE_KEY)] = None,
) -> AccessTokenOut:
    if refresh_token is None:
        raise UnauthorizedError
    new_access_token, rotated_refresh_token = await refresh_tokens(async_session, refresh_token)
    set_refresh_token_cookie(response, rotated_refresh_token)
    return new_access_token


@router.post("/logout", status_code=status.HTTP_204_NO_CONTENT)
async def logout(
    async_session: AsyncSessionDep,
    response: Response,
    refresh_token: Annotated[str | None, Cookie(alias=ac.RT_COOKIE_KEY)] = None,
) -> None:
    if refresh_token is not None:
        with suppress(InvalidCredentialsError):
            await revoke_session_family(async_session, refresh_token, commit=True)
    delete_refresh_token_cookie(response)


@router.get("/ws-token")
async def get_websocket_token(
    current_user: Annotated[UserOut, Depends(get_current_user)],
    response: Response,
) -> AccessTokenOut:
    # tell the browser to not save the response anywhere in the disk or memory
    response.headers["Cache-Control"] = "no-store"
    return AccessTokenOut(
        access_token=create_access_token(
            AccessTokenProvidedData(sub=current_user.uid), for_websockets=True
        )
    )
