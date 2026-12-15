import datetime as dt

from fastapi import HTTPException, status
from pydantic import UUID4
from sqlalchemy import delete, exists, select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from untitled_python_project_1.auth.exceptions import UnauthorizedError
from untitled_python_project_1.chats.exceptions import ChatNotFoundError
from untitled_python_project_1.chats.models import Chat, ChatsUsers, ChatType, Message
from untitled_python_project_1.chats.schemas import (
    ChatIn,
    ChatOut,
    ChatsUsersIn,
    ChatsUsersOut,
    MessageIn,
    MessageOut,
    MessageUpdateIn,
)
from untitled_python_project_1.users.exceptions import UserNotFoundError
from untitled_python_project_1.users.models import User
from untitled_python_project_1.users.schemas import UserOut


async def get_all_chats(async_session: AsyncSession) -> list[ChatOut]:
    result = await async_session.execute(select(Chat))
    return [ChatOut.model_validate(chat) for chat in result.scalars().all()]


async def get_chat(async_session: AsyncSession, cid: UUID4) -> ChatOut | None:
    chat = await async_session.get(Chat, cid)
    return ChatOut.model_validate(chat) if chat is not None else None


async def create_chat(async_session: AsyncSession, chat_in: ChatIn, uid: UUID4) -> ChatOut:
    new_chat = Chat(name=chat_in.name, type=chat_in.type)
    async_session.add(new_chat)
    await async_session.flush()
    async_session.add(ChatsUsers(cid=new_chat.cid, uid=uid))
    await async_session.commit()
    await async_session.refresh(new_chat)
    return ChatOut.model_validate(new_chat)


async def update_chat_name(
    async_session: AsyncSession, cid: UUID4, name: str | None, uid: UUID4
) -> ChatOut:
    chat = await async_session.get(Chat, cid)
    if chat is None:
        raise ChatNotFoundError(cid)
    if not await is_user_a_chat_participant(async_session, uid, cid):
        raise UnauthorizedError
    if (chat.type == ChatType.GROUP) and ((name is None) or (not name.strip())):
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail="Group chats must have a non-empty name",
        )
    chat.name = name
    await async_session.commit()
    await async_session.refresh(chat)
    return ChatOut.model_validate(chat)


async def delete_chat(async_session: AsyncSession, cid: UUID4, uid: UUID4) -> ChatOut:
    chat = await async_session.get(Chat, cid)
    if chat is None:
        raise ChatNotFoundError(cid)
    if not await is_user_a_chat_participant(async_session, uid, cid):
        raise UnauthorizedError
    deleted_chat = ChatOut.model_validate(chat)
    await async_session.execute(delete(ChatsUsers).where(ChatsUsers.cid == cid))
    await async_session.execute(delete(Message).where(Message.cid == cid))
    await async_session.delete(chat)
    await async_session.commit()
    return deleted_chat


async def is_user_a_chat_participant(async_session: AsyncSession, uid: UUID4, cid: UUID4) -> bool:
    result = await async_session.scalar(
        exists().where(ChatsUsers.uid == uid, ChatsUsers.cid == cid).select()
    )
    return result if result is not None else False


async def get_all_chats_of_user(async_session: AsyncSession, uid: UUID4) -> list[ChatOut]:
    stmt = select(ChatsUsers).where(ChatsUsers.uid == uid).options(selectinload(ChatsUsers.chat))
    result = await async_session.execute(stmt)
    chats_users = result.scalars().all()
    chats = [cu.chat for cu in chats_users]
    return [ChatOut.model_validate(chat) for chat in chats]


async def get_all_chat_participants(
    async_session: AsyncSession, cid: UUID4, requester_uid: UUID4
) -> list[UserOut]:
    if not await is_user_a_chat_participant(async_session, requester_uid, cid):
        raise UnauthorizedError
    stmt = select(ChatsUsers).where(ChatsUsers.cid == cid).options(selectinload(ChatsUsers.user))
    result = await async_session.execute(stmt)
    chats_users = result.scalars().all()
    users = [cu.user for cu in chats_users]
    return [UserOut.model_validate(user) for user in users]


async def create_chat_user(
    async_session: AsyncSession, chat_user_in: ChatsUsersIn, requester_uid: UUID4
) -> ChatsUsersOut:
    if await async_session.get(Chat, chat_user_in.cid) is None:
        raise ChatNotFoundError(chat_user_in.cid)
    if not await is_user_a_chat_participant(async_session, requester_uid, chat_user_in.cid):
        raise UnauthorizedError
    if await async_session.get(User, chat_user_in.uid) is None:
        raise UserNotFoundError(chat_user_in.uid)
    if await async_session.get(ChatsUsers, (chat_user_in.cid, chat_user_in.uid)) is not None:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="User is already a participant in this chat",
        )

    chats_user = ChatsUsers(cid=chat_user_in.cid, uid=chat_user_in.uid)
    async_session.add(chats_user)
    await async_session.commit()
    await async_session.refresh(chats_user)
    return ChatsUsersOut.model_validate(chats_user)


async def delete_chat_user(
    async_session: AsyncSession, cid: UUID4, uid: UUID4, requester_uid: UUID4
) -> ChatsUsersOut:
    if await async_session.get(Chat, cid) is None:
        raise ChatNotFoundError(cid)
    if not await is_user_a_chat_participant(async_session, requester_uid, cid):
        raise UnauthorizedError
    chats_user = await async_session.get(ChatsUsers, (cid, uid))
    if chats_user is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="User is not a participant in this chat",
        )

    deleted_chats_user = ChatsUsersOut.model_validate(chats_user)
    await async_session.delete(chats_user)
    await async_session.commit()
    return deleted_chats_user


async def get_all_chat_messages(
    async_session: AsyncSession, cid: UUID4, requester_uid: UUID4
) -> list[MessageOut]:
    if not await is_user_a_chat_participant(async_session, requester_uid, cid):
        raise UnauthorizedError
    stmt = select(Message).where(Message.cid == cid).order_by(Message.created_at, Message.mid)
    result = await async_session.execute(stmt)
    return [MessageOut.model_validate(message) for message in result.scalars().all()]


async def create_chat_message(
    async_session: AsyncSession, message_in: MessageIn, requester_uid: UUID4
) -> MessageOut:
    if (requester_uid != message_in.uid) or (
        not await is_user_a_chat_participant(async_session, requester_uid, message_in.cid)
    ):
        raise UnauthorizedError

    new_chat_message = Message(
        cid=message_in.cid,
        uid=message_in.uid,
        content=message_in.content,
        created_at=dt.datetime.now(tz=dt.UTC),
        modified_at=None,
    )
    async_session.add(new_chat_message)
    await async_session.commit()
    await async_session.refresh(new_chat_message)
    return MessageOut.model_validate(new_chat_message)


async def update_chat_message(
    async_session: AsyncSession,
    cid: UUID4,
    mid: int,
    message_update_in: MessageUpdateIn,
    uid: UUID4,
) -> MessageOut:
    if not await is_user_a_chat_participant(async_session, uid, cid):
        raise UnauthorizedError
    message = await async_session.get(Message, mid)
    if (message is None) or (message.cid != cid):
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Message not found")
    if message.uid != uid:
        raise UnauthorizedError

    message.content = message_update_in.content
    message.modified_at = dt.datetime.now(tz=dt.UTC)
    await async_session.commit()
    await async_session.refresh(message)
    return MessageOut.model_validate(message)


async def delete_chat_message(
    async_session: AsyncSession, cid: UUID4, mid: int, uid: UUID4
) -> MessageOut:
    if not await is_user_a_chat_participant(async_session, uid, cid):
        raise UnauthorizedError
    message = await async_session.get(Message, mid)
    if (message is None) or (message.cid != cid):
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Message not found")
    if message.uid != uid:
        raise UnauthorizedError

    deleted_message = MessageOut.model_validate(message)
    await async_session.delete(message)
    await async_session.commit()
    return deleted_message
