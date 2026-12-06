import datetime as dt

from pydantic import UUID4
from sqlalchemy import exists, select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from untitled_python_project_1.chats.models import ChatsUsers, Message
from untitled_python_project_1.chats.schemas import (
    ChatOut,
    MessageGeneratedData,
    MessageIn,
    MessageOut,
    MessageProvidedData,
)
from untitled_python_project_1.users.schemas import UserOut


async def create_chat_message(async_session: AsyncSession, message_in: MessageIn) -> MessageOut:
    # make sure the creation is authenticated and authorized before calling this function
    provided_data: MessageProvidedData = {
        "cid": message_in.cid,
        "uid": message_in.uid,
        "content": message_in.content,
    }
    generated_data: MessageGeneratedData = {
        "created_at": dt.datetime.now(tz=dt.UTC),
        "modified_at": None,
    }
    new_message_data = {**provided_data, **generated_data}
    new_chat_message = Message(**new_message_data)
    async_session.add(new_chat_message)
    await async_session.commit()
    await async_session.refresh(new_chat_message)
    return MessageOut.model_validate(new_chat_message)


async def get_all_chats_of_user(async_session: AsyncSession, uid: UUID4) -> list[ChatOut]:
    stmt = select(ChatsUsers).where(ChatsUsers.uid == uid).options(selectinload(ChatsUsers.chat))
    result = await async_session.execute(stmt)
    chats_users = result.scalars().all()
    chats = [cu.chat for cu in chats_users]
    return [ChatOut.model_validate(chat) for chat in chats]


async def get_all_chat_participants(async_session: AsyncSession, cid: UUID4) -> list[UserOut]:
    stmt = select(ChatsUsers).where(ChatsUsers.cid == cid).options(selectinload(ChatsUsers.user))
    result = await async_session.execute(stmt)
    chats_users = result.scalars().all()
    users = [cu.user for cu in chats_users]
    return [UserOut.model_validate(user) for user in users]


async def is_user_a_chat_participant(async_session: AsyncSession, uid: UUID4, cid: UUID4) -> bool:
    result = await async_session.scalar(
        exists().where(ChatsUsers.uid == uid, ChatsUsers.cid == cid).select()
    )
    return result if result is not None else False
