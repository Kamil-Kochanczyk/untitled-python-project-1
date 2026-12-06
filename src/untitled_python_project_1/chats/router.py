from typing import Annotated

from fastapi import APIRouter, Depends, WebSocket, WebSocketDisconnect
from fastapi.responses import HTMLResponse
from pydantic import ValidationError
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from untitled_python_project_1.auth.exceptions import UnauthorizedError
from untitled_python_project_1.chats.utils import get_html_frontend
from untitled_python_project_1.dependencies import (
    get_async_session_maker,
    get_redis_client_wrapper,
    get_websocket_conn_manager,
)
from untitled_python_project_1.redis import RedisClientWrapper
from untitled_python_project_1.users.dependencies import get_current_ws_user
from untitled_python_project_1.users.schemas import WebSocketUserWrapper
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
type WebSocketConnManagerDep = Annotated[WebSocketConnManager, Depends(get_websocket_conn_manager)]
type RedisClientWrapperDep = Annotated[RedisClientWrapper, Depends(get_redis_client_wrapper)]
type CurrentWSUserDep = Annotated[WebSocketUserWrapper, Depends(get_current_ws_user)]


router = APIRouter(prefix="/chats", tags=["Chats"])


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
