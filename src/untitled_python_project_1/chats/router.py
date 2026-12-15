from typing import Annotated

from fastapi import APIRouter, Depends, WebSocket, WebSocketDisconnect, status
from fastapi.responses import HTMLResponse
from pydantic import UUID4, ValidationError
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from untitled_python_project_1.auth.exceptions import UnauthorizedError
from untitled_python_project_1.chats import service as cs
from untitled_python_project_1.chats.dependencies import get_chat_by_cid
from untitled_python_project_1.chats.schemas import (
    ChatIn,
    ChatOut,
    ChatsUsersIn,
    ChatsUsersOut,
    ChatUpdateIn,
    MessageIn,
    MessageOut,
    MessageUpdateIn,
)
from untitled_python_project_1.chats.utils import get_html_frontend
from untitled_python_project_1.config import GlobalSettings
from untitled_python_project_1.dependencies import (
    get_async_session,
    get_async_session_maker,
    get_redis_client_wrapper,
    get_websocket_conn_manager,
)
from untitled_python_project_1.redis import RedisClientWrapper
from untitled_python_project_1.users.dependencies import get_current_user, get_current_ws_user
from untitled_python_project_1.users.schemas import UserOut, WebSocketUserWrapper
from untitled_python_project_1.websocket import (
    ClientToServerWebSocketMessage,
    ServerToClientWebSocketMessage,
    ServerToServerWebSocketMessage,
    UserDisconnectedMessage,
    WebSocketConnManager,
    WebSocketErrorMessage,
    WebSocketNamespace,
)

type AsyncSessionMakerDep = Annotated[
    async_sessionmaker[AsyncSession], Depends(get_async_session_maker)
]
type AsyncSessionDep = Annotated[AsyncSession, Depends(get_async_session)]
type WebSocketConnManagerDep = Annotated[WebSocketConnManager, Depends(get_websocket_conn_manager)]
type RedisClientWrapperDep = Annotated[RedisClientWrapper, Depends(get_redis_client_wrapper)]
type CurrentUserDep = Annotated[UserOut, Depends(get_current_user)]
type CurrentWSUserDep = Annotated[WebSocketUserWrapper, Depends(get_current_ws_user)]


router = APIRouter(prefix="/chats", tags=["Chats"])


@router.get("/")
async def get_all_chats(async_session: AsyncSessionDep) -> list[ChatOut]:
    app_mode = GlobalSettings.get_global_settings().mode
    if app_mode in {"dev", "test"}:
        return await cs.get_all_chats(async_session)
    raise UnauthorizedError


@router.get("/me")
async def get_my_chats(
    current_user: CurrentUserDep, async_session: AsyncSessionDep
) -> list[ChatOut]:
    return await cs.get_all_chats_of_user(async_session, current_user.uid)


@router.get("/{cid}")
async def get_chat(chat_out: Annotated[ChatOut, Depends(get_chat_by_cid)]) -> ChatOut:
    app_mode = GlobalSettings.get_global_settings().mode
    if app_mode in {"dev", "test"}:
        return chat_out
    raise UnauthorizedError


@router.post("/", status_code=status.HTTP_201_CREATED)
async def create_chat(
    chat_in: ChatIn, current_user: CurrentUserDep, async_session: AsyncSessionDep
) -> ChatOut:
    return await cs.create_chat(async_session, chat_in, current_user.uid)


@router.put("/{cid}")
async def update_chat(
    cid: UUID4,
    updated_chat: ChatUpdateIn,
    current_user: CurrentUserDep,
    async_session: AsyncSessionDep,
) -> ChatOut:
    return await cs.update_chat_name(async_session, cid, updated_chat.name, current_user.uid)


@router.delete("/{cid}")
async def delete_chat(
    cid: UUID4, current_user: CurrentUserDep, async_session: AsyncSessionDep
) -> ChatOut:
    return await cs.delete_chat(async_session, cid, current_user.uid)


@router.get("/users/{cid}")
async def get_chat_users(
    cid: UUID4,
    current_user: CurrentUserDep,
    async_session: AsyncSessionDep,
) -> list[UserOut]:
    return await cs.get_all_chat_participants(async_session, cid, current_user.uid)


@router.post("/users/", status_code=status.HTTP_201_CREATED)
async def create_chat_user(
    chat_user_in: ChatsUsersIn,
    current_user: CurrentUserDep,
    async_session: AsyncSessionDep,
) -> ChatsUsersOut:
    return await cs.create_chat_user(async_session, chat_user_in, current_user.uid)


@router.delete("/users/{cid}/{uid}")
async def delete_chat_user(
    cid: UUID4,
    uid: UUID4,
    current_user: CurrentUserDep,
    async_session: AsyncSessionDep,
) -> ChatsUsersOut:
    return await cs.delete_chat_user(async_session, cid, uid, current_user.uid)


@router.get("/messages/{cid}")
async def get_chat_messages(
    cid: UUID4,
    current_user: CurrentUserDep,
    async_session: AsyncSessionDep,
) -> list[MessageOut]:
    return await cs.get_all_chat_messages(async_session, cid, current_user.uid)


@router.post("/messages/", status_code=status.HTTP_201_CREATED)
async def create_chat_message(
    current_user: CurrentUserDep,
    message_in: MessageIn,
    async_session: AsyncSessionDep,
) -> MessageOut:
    return await cs.create_chat_message(async_session, message_in, current_user.uid)


@router.put("/messages/{cid}/{mid}")
async def update_chat_message(
    cid: UUID4,
    mid: int,
    current_user: CurrentUserDep,
    message_update_in: MessageUpdateIn,
    async_session: AsyncSessionDep,
) -> MessageOut:
    return await cs.update_chat_message(
        async_session, cid, mid, message_update_in, current_user.uid
    )


@router.delete("/messages/{cid}/{mid}")
async def delete_chat_message(
    cid: UUID4,
    mid: int,
    current_user: CurrentUserDep,
    async_session: AsyncSessionDep,
) -> MessageOut:
    return await cs.delete_chat_message(async_session, cid, mid, current_user.uid)


@router.websocket("/ws/users")
async def websocket_users_server(
    websocket: WebSocket,
    async_session_maker: AsyncSessionMakerDep,
    websocket_conn_manager: WebSocketConnManagerDep,
    redis_client_wrapper: RedisClientWrapperDep,
    current_ws_user: CurrentWSUserDep,
) -> None:
    if current_ws_user.user_out is None:
        await websocket.accept()
        await websocket.close(code=current_ws_user.status, reason=current_ws_user.reason)  # type: ignore[]  # model validator ensures correct None behavior
        return
    uid = current_ws_user.user_out.uid
    await websocket_conn_manager.accept_add(uid, websocket, [WebSocketNamespace.USERS])
    disconnected = False
    try:
        while True:
            received = await websocket.receive_text()
            try:
                parsed = ClientToServerWebSocketMessage.from_json(received)
                processed = await parsed.message.handle(
                    ws_conn_manager=websocket_conn_manager,
                    asession_maker=async_session_maker,
                    uid=uid,
                )
                if processed is not None:
                    await redis_client_wrapper.notify_peers(
                        ServerToServerWebSocketMessage.wrap(processed)
                    )
            except UnauthorizedError:
                await websocket.send_text(
                    ServerToClientWebSocketMessage.wrap(
                        WebSocketErrorMessage(payload="Unauthorized access")
                    ).to_json()
                )
            except ValidationError:
                await websocket.send_text(
                    ServerToClientWebSocketMessage.wrap(
                        WebSocketErrorMessage(payload="Unknown message format")
                    ).to_json()
                )
                continue
    except WebSocketDisconnect:
        disconnected = True
    finally:
        websocket_conn_manager.remove(uid, websocket, [WebSocketNamespace.USERS], clean_set=True)
        # only notify peers if user disconnected normally
        if disconnected:
            await redis_client_wrapper.notify_peers(
                ServerToServerWebSocketMessage.wrap(UserDisconnectedMessage(payload=uid))
            )


@router.get("/ws/frontend")
async def get_frontend() -> HTMLResponse:
    return HTMLResponse(get_html_frontend())
