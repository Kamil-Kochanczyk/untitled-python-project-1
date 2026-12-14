from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Response, status
from pydantic import UUID4
from sqlalchemy.ext.asyncio import AsyncSession

import untitled_python_project_1.users.service as us
from untitled_python_project_1.auth.exceptions import UnauthorizedError
from untitled_python_project_1.auth.schemas import (
    AccessTokenOut,
    AccessTokenProvidedData,
)
from untitled_python_project_1.auth.service import create_access_token, create_refresh_token
from untitled_python_project_1.auth.utils import set_refresh_token_cookie
from untitled_python_project_1.config import GlobalSettings
from untitled_python_project_1.dependencies import get_async_session
from untitled_python_project_1.users.dependencies import (
    get_current_user,
    get_existing_uid,
    get_optional_current_user,
    get_user_by_uid,
    get_user_with_valid_email,
    get_user_with_valid_email_optional,
)
from untitled_python_project_1.users.schemas import (
    UserIn,
    UserOptionalIn,
    UserOut,
)

# type AsyncConnectionDep = Annotated[AsyncConnection, Depends(get_async_connection)]
type AsyncSessionDep = Annotated[AsyncSession, Depends(get_async_session)]
type CurrentUserDep = Annotated[UserOut, Depends(get_current_user)]
type CurrentOptionalUserDep = Annotated[UserOut | None, Depends(get_optional_current_user)]
type ExistingUIDDep = Annotated[UUID4 | None, Depends(get_existing_uid)]
type ValidUsernameAndEmailDep = Annotated[UserIn, Depends(get_user_with_valid_email)]
type ValidOptionalUsernameAndEmailDep = Annotated[
    UserOptionalIn, Depends(get_user_with_valid_email_optional)
]


router = APIRouter(prefix="/users", tags=["Users"])


@router.get("/")
async def get_all_users(async_session: AsyncSessionDep) -> list[UserOut]:
    app_mode = GlobalSettings.get_global_settings().mode
    if app_mode in {"dev", "test"}:
        return await us.get_all_users(async_session)
    raise UnauthorizedError


@router.get("/me")
async def get_me(current_user: CurrentUserDep) -> UserOut:
    return current_user


@router.get("/{uid}")
async def get_user(user_out: Annotated[UserOut, Depends(get_user_by_uid)]) -> UserOut:
    app_mode = GlobalSettings.get_global_settings().mode
    if app_mode in {"dev", "test"}:
        return user_out
    raise UnauthorizedError


@router.post("/", status_code=status.HTTP_201_CREATED)
async def create_user(
    user_in: ValidUsernameAndEmailDep, async_session: AsyncSessionDep, response: Response
) -> AccessTokenOut:
    created_user = await us.create_user(async_session, user_in)
    access_token = create_access_token(AccessTokenProvidedData(sub=created_user.uid))
    access_token_out = AccessTokenOut(access_token=access_token)
    refresh_token = await create_refresh_token(
        async_session, created_user.uid, session_family_id=None, commit=True
    )
    set_refresh_token_cookie(response, refresh_token)
    return access_token_out


@router.put("/{uid}")
async def update_user(
    uid: ExistingUIDDep,
    updated_user: ValidUsernameAndEmailDep,
    optional_current_user: CurrentOptionalUserDep,
    async_session: AsyncSessionDep,
    response: Response,
) -> UserOut | AccessTokenOut:
    if uid is None:
        response.status_code = status.HTTP_201_CREATED
        created_user = await us.create_user(async_session, updated_user)
        access_token = create_access_token(AccessTokenProvidedData(sub=created_user.uid))
        access_token_out = AccessTokenOut(access_token=access_token)
        refresh_token = await create_refresh_token(
            async_session, created_user.uid, session_family_id=None, commit=True
        )
        set_refresh_token_cookie(response, refresh_token)
        return access_token_out
    if (optional_current_user is None) or (optional_current_user.uid != uid):
        raise UnauthorizedError
    return await us.update_user(async_session, uid, updated_user)


@router.patch("/{uid}")
async def partially_update_user(
    uid: ExistingUIDDep,
    partially_updated_user: ValidOptionalUsernameAndEmailDep,
    current_user: CurrentUserDep,
    async_session: AsyncSessionDep,
) -> UserOut:
    if uid is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Cannot update user with the given uid: such user doesn't exist",
        )
    if current_user.uid != uid:
        raise UnauthorizedError
    return await us.partially_update_user(async_session, uid, partially_updated_user)


@router.delete("/{uid}")
async def delete_user(
    uid: ExistingUIDDep, current_user: CurrentUserDep, async_session: AsyncSessionDep
) -> UserOut:
    if uid is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Cannot delete user with the given uid: such user doesn't exist",
        )
    if current_user.uid != uid:
        raise UnauthorizedError
    return await us.delete_user(async_session, uid)
