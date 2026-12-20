from collections.abc import Awaitable
from types import TracebackType
from typing import Any, Protocol, Self

import redis.asyncio as aredis
from redis.asyncio.client import PubSub

from untitled_python_project_1.config import GlobalSettings
from untitled_python_project_1.websocket import ServerToServerWebSocketMessage

# Redis here is responsible for backend-to-backend communication using pub/sub
# server A receives a message and publishes it to server A, server B, etc.
# each server handles the received message accordingly


# the publish and receive handlers define what happens with the messages sent between backends (app instances) upon receiving and upon sending
# publish handler makes sure the message exits as a valid string through a pubsub channel to other backends
# receive handler makes sure the message is handled correctly at the application level according to its type
# at the application level and depending on the message type, the message can be for example:
# - used to save some new state in the database
# - passed on to other backends with some changed format
# for example:
# - (1) backend receives CreateNewChatMessage message from frontend through a websocket connection
# - (2) backend handles the creation of new chat message in the database based on the payload inside CreateNewChatMessage
# - (3) after that, application notifies other backends with NewChatMessageSuccessfullyCreated message throught the pubsub channel
# - (4) other backends receive the NewChatMessageSuccessfullyCreated message through the pubsub channel
# - (5) they send the received NewChatMessageSuccessfullyCreated meesage through their websocket connections to the appropriate frontends
# here, publish handler is responsible for (3) and receive handler is responsible for (4)
# handlers define their logic polimorphically, based on the type of the received message
# each message type is a Pydantic model with its own corresponding handler


# flow: frontend -> message_in -> backend -> database -> backend -> message_out -> other_backend -> message_out -> other_frontend
#            <websocket>   <websocket>                        <pubsub>       <pubsub>        <websocket>     <websocket>
#                                                           <publish>(3)    <receive>(4)


# therefore, for each flow, we should generally have two Pydantic models: one for message_in, one for message_out (each with its own handler)


# note: this flow of course can be simplified, if we use an http endpoint for handling the message_in
# then, the websocket endpoints are only used to handle message_out


# define the function signatures for type checkers with Protocol
# this can be used for duck typing


# function that defines the logic for validating any kind of data
# and making sure that it becomes a valid string to send through a pubsub channel
class MessagePublishHandler(Protocol):
    def __call__(self, message: Any, **kwargs: Any) -> str: ...


# function that defines the logic for validating string data received through a pubsub channel
# and making sure it is then handled according to your will
class MessageReceiveHandler(Protocol):
    def __call__(self, message: str, **kwargs: Any) -> Awaitable[None]: ...


class RedisClientWrapper:
    def __init__(
        self,
        redis_client_config: dict[str, Any],
        pubsub_channel: str,
        message_publish_handler: MessagePublishHandler,
        message_receive_handler: MessageReceiveHandler,
    ):
        self.redis_client_config = redis_client_config
        self.pubsub_channel = pubsub_channel
        self.message_publish_handler = message_publish_handler
        self.message_receive_handler = message_receive_handler
        self.redis_client: aredis.Redis
        self.pubsub: PubSub

    async def __aenter__(self) -> Self:
        self.redis_client = aredis.Redis(**self.redis_client_config)
        await self.redis_client.ping()
        self.pubsub = self.redis_client.pubsub()
        await self.pubsub.subscribe(self.pubsub_channel)
        return self

    async def __aexit__(
        self,
        exc_type: type[BaseException] | None,
        exc: BaseException | None,
        tb: TracebackType | None,
    ) -> None:
        await self.pubsub.aclose()
        await self.redis_client.aclose()

    async def notify_peers(self, message: ServerToServerWebSocketMessage, **kwargs: Any) -> None:
        await self.redis_client.publish(
            self.pubsub_channel, self.message_publish_handler(message, **kwargs)
        )

    async def get_listening_coroutine(
        self,
        **kwargs: Any,
    ) -> None:
        # this function is suppossed to be invoked once and be running in the background
        # don't use it inside the endpoints or in any other places
        async for message in self.pubsub.listen():
            if message["type"] == "message":
                actual_msg = message["data"]
                await self.message_receive_handler(actual_msg, **kwargs)

    @staticmethod
    def get_redis_client_config() -> dict[str, Any]:
        global_settings = GlobalSettings.get_global_settings()
        return {
            "host": global_settings.redis_host,
            "port": global_settings.redis_port,
            "db": global_settings.redis_db_number,
            "password": global_settings.redis_pswd.get_secret_value(),
            "decode_responses": True,  # decode immediately from bytes to strings
        }

    @staticmethod
    def get_pubsub_channel() -> str:
        return "fastapi_workers"
