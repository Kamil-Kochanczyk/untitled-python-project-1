from typing import Annotated

from fastapi import Depends
from fastapi.security import HTTPAuthorizationCredentials

from untitled_python_project_1.auth import bearer, optional_bearer


async def get_bearer_token(
    credentials: Annotated[HTTPAuthorizationCredentials, Depends(bearer)],
) -> str:
    return credentials.credentials


async def get_optional_bearer_token(
    credentials: Annotated[HTTPAuthorizationCredentials | None, Depends(optional_bearer)],
) -> str | None:
    return credentials.credentials if credentials is not None else None
