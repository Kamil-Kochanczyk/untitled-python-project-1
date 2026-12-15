from typing import Annotated

from fastapi import Depends
from pydantic import UUID4
from sqlalchemy.ext.asyncio import AsyncSession

import untitled_python_project_1.chats.service as cs
from untitled_python_project_1.chats.exceptions import ChatNotFoundError
from untitled_python_project_1.chats.schemas import ChatOut
from untitled_python_project_1.dependencies import get_async_session


async def get_chat_by_cid(
    cid: UUID4,
    async_session: Annotated[AsyncSession, Depends(get_async_session)],
) -> ChatOut:
    chat = await cs.get_chat(async_session, cid)
    if chat is None:
        raise ChatNotFoundError(cid)
    return chat
