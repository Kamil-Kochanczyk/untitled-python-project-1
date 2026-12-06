from collections.abc import AsyncGenerator

from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker
from starlette.requests import HTTPConnection

from untitled_python_project_1.database import asession_maker
from untitled_python_project_1.redis import RedisClientWrapper
from untitled_python_project_1.websocket import WebSocketConnManager

# async def get_async_connection(request: Request) -> AsyncGenerator[AsyncConnection]:
#     apool: AsyncConnectionPool = request.app.state.apool
#     async with apool.connection() as aconn:
#         yield aconn


async def get_async_session_maker() -> async_sessionmaker[AsyncSession]:
    return asession_maker


async def get_async_session() -> AsyncGenerator[AsyncSession]:
    # session cached per request, not globally
    async with asession_maker() as asession:
        yield asession


async def get_websocket_conn_manager(request: HTTPConnection) -> WebSocketConnManager:
    websocket_conn_manager: WebSocketConnManager = request.app.state.websocket_conn_manager
    return websocket_conn_manager


async def get_redis_client_wrapper(request: HTTPConnection) -> RedisClientWrapper:
    redis_client_wrapper: RedisClientWrapper = request.app.state.redis_client_wrapper
    return redis_client_wrapper
