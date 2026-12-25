import asyncio
import time
from collections.abc import AsyncGenerator, Awaitable, Callable
from contextlib import asynccontextmanager, suppress
from typing import Any, Literal

from fastapi import FastAPI, Request, Response, status
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from pydantic import ValidationError

from untitled_python_project_1.auth import router as auth_router
from untitled_python_project_1.chats import router as chats_router
from untitled_python_project_1.chats.exceptions import ChatNotFoundError
from untitled_python_project_1.database import asession_maker
from untitled_python_project_1.redis import RedisClientWrapper
from untitled_python_project_1.users import router as users_router
from untitled_python_project_1.users.exceptions import (
    EmailAlreadyExistsError,
    UserDeactivatedError,
    UsernameAlreadyExistsError,
    UserNotFoundError,
)
from untitled_python_project_1.websocket import (
    NoneMessageFormatError,
    PublisMessageFormatError,
    ReceiveMessageFormatError,
    ServerToServerWebSocketMessage,
    WebSocketConnManager,
)


@asynccontextmanager
async def lifespan(fastapi_app: FastAPI) -> AsyncGenerator[None]:
    # async with AsyncConnectionPool(
    #     conninfo=GlobalSettings.get_global_settings().get_db_url,
    #     min_size=2,
    #     max_size=10,
    #     open=False,
    # ) as apool:
    #     async with apool.connection() as aconn:
    #         users_exist = await us.create_users(aconn)
    #         if not users_exist:
    #             raise RuntimeError("users database does not exist and could not be created")
    #     fastapi_app.state.apool = apool
    #     yield
    # await init_models()

    websocket_conn_manager = WebSocketConnManager()
    fastapi_app.state.websocket_conn_manager = websocket_conn_manager

    # this function handles pubsub's publish behavior
    def websocket_message_publish_handler(message: Any, **kwargs: Any) -> str:  # noqa: ARG001
        if message is None:
            raise NoneMessageFormatError("None as websocket message format (expected not-None)")
        if isinstance(message, ServerToServerWebSocketMessage):
            return message.to_json()
        raise PublisMessageFormatError("Unknown websocket message format")

    # this function runs in the background and handles background pubsub's receive behavior
    # usually, it should only work with message types that only require to be routed to the appropriate websockets
    # so the message handlers should return None
    # other types of messages (those that don't return None) should be used e.g. inside app's endpoints
    async def websocket_message_receive_handler(message: str, **kwargs: Any) -> None:
        try:
            parsed = ServerToServerWebSocketMessage.from_json(message)
            await parsed.message.handle(**kwargs)
        except ValidationError as ve:
            raise ReceiveMessageFormatError("Unknown websocket message format") from ve

    async with RedisClientWrapper(
        RedisClientWrapper.get_redis_client_config(),
        RedisClientWrapper.get_pubsub_channel(),
        websocket_message_publish_handler,
        websocket_message_receive_handler,
    ) as redis_client_wrapper:
        fastapi_app.state.redis_client_wrapper = redis_client_wrapper
        listening_task = asyncio.create_task(
            redis_client_wrapper.get_listening_coroutine(
                ws_conn_manager=websocket_conn_manager, asession_maker=asession_maker
            )
        )
        yield
        listening_task.cancel()
        with suppress(asyncio.CancelledError):
            await listening_task


app = FastAPI(lifespan=lifespan, openapi_url=None)
app.include_router(users_router.router)
app.include_router(auth_router.router)
app.include_router(chats_router.router)


@app.exception_handler(UserNotFoundError)
async def user_not_found_error_handler(_: Request, exc: UserNotFoundError) -> JSONResponse:
    return JSONResponse(
        status_code=status.HTTP_404_NOT_FOUND,
        content={"detail": f"User with uid {exc.uid} not found in the user database."},
    )


@app.exception_handler(UserDeactivatedError)
async def user_deactivated_error_handler(_: Request, exc: UserDeactivatedError) -> JSONResponse:
    return JSONResponse(
        status_code=status.HTTP_404_NOT_FOUND,
        content={"detail": f"User with uid {exc.uid} is deactivated."},
    )


@app.exception_handler(UsernameAlreadyExistsError)
async def username_already_exists_error(
    _: Request, exc: UsernameAlreadyExistsError
) -> JSONResponse:
    return JSONResponse(
        status_code=status.HTTP_409_CONFLICT,
        content={"detail": f"User with username {exc.username} already exists"},
    )


@app.exception_handler(EmailAlreadyExistsError)
async def email_already_exists_error(_: Request, exc: EmailAlreadyExistsError) -> JSONResponse:
    return JSONResponse(
        status_code=status.HTTP_409_CONFLICT,
        content={"detail": f"User with email {exc.email} already exists"},
    )


@app.exception_handler(ChatNotFoundError)
async def chat_not_found_error_handler(_: Request, exc: ChatNotFoundError) -> JSONResponse:
    return JSONResponse(
        status_code=status.HTTP_404_NOT_FOUND,
        content={"detail": f"Chat with cid {exc.cid} not found in the chat database."},
    )


# intercepts incoming request and outgoing responses
@app.middleware("http")
async def add_process_time_header(
    request: Request, call_next: Callable[[Request], Awaitable[Response]]
) -> Response:
    start = time.perf_counter()
    response = await call_next(request)
    process_time = time.perf_counter() - start
    response.headers["X-Process-Time"] = str(process_time)
    return response


# add this last (after all other custom middlewares)
# the last middleware added executes first on incoming requests and last on outgoing responses
app.add_middleware(
    CORSMiddleware,
    allow_origins=["https://www.google.com"],
    allow_credentials=True,
    allow_methods=["GET"],
    allow_headers=["*"],
)


@app.get("/")
async def root() -> dict[str, Any]:
    return {"Bello": "Papaya"}


@app.get("/healthcheck")
async def healthcheck() -> Literal["healthy"]:
    return "healthy"


# @app.get("/time")
# async def curr_time() -> str:
#     return dt.datetime.now(tz=dt.UTC).isoformat()


# @app.get("/bigdata")
# async def big_data() -> dict[str, str]:
#     return {"data": "gzip compression big data\n" * 40_000}
