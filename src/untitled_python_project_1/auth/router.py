from typing import Annotated

from fastapi import APIRouter, Depends
from sqlalchemy.ext.asyncio import AsyncSession

from untitled_python_project_1.auth.exceptions import LogInInvalidError
from untitled_python_project_1.auth.schemas import AccessTokenProvidedData, LogInFormData, TokenOut
from untitled_python_project_1.auth.service import create_access_token
from untitled_python_project_1.dependencies import get_async_session
from untitled_python_project_1.users.exceptions import UserDeactivatedError
from untitled_python_project_1.users.service import (
    check_user_password,
    get_user_by_username_or_email,
)

type AsyncSessionDep = Annotated[AsyncSession, Depends(get_async_session)]

router = APIRouter(prefix="/auth", tags=["Auth"])


@router.post("/login")
async def login(login_data: LogInFormData, async_session: AsyncSessionDep) -> TokenOut:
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
    token_out = TokenOut(access_token=access_token)
    return token_out
