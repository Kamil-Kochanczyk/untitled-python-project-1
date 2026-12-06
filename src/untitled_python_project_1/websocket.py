from __future__ import annotations

from abc import ABC, abstractmethod
from enum import StrEnum, unique
from typing import Annotated, Any, Literal, Self

from fastapi import WebSocket, WebSocketDisconnect
from pydantic import UUID4, BaseModel, Field
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

import untitled_python_project_1.chats.service as cs
from untitled_python_project_1.auth.exceptions import UnauthorizedError
from untitled_python_project_1.chats.schemas import MessageIn, MessageOut  # noqa: TC001

# this module is responsible for keeping track of and managing backend-frontend connections
# it also specifies the format of messages sent between backends and frontends
# each format specifies its own function which dictates how message is handled at the application level
# to learn more, you can also read the comments in redis.py


# WebSockets here are responsible for backend-frontend communication
# one websocket represents one physical backend-frontend communication line
# each app instance stores its websocket connections using a set
# websocket connections are logically differentiated using unique ids
# one backend-frontend connection may be described by many different types of ids
# e.g. one user with uid1 opens two chats with cid1 and cid2 in two tabs
# if these two tabs call a websocket endpoint "/ws/{uid}":
# - two different websockets are created in the backend
# if these two tabs call websocket endpoints "/ws/{cid1}" and "/ws/{cid2}":
# - two different websockets are created in the backend
# if one tab calls both "/ws/users/uid" and "/ws/chats/cid":
# - two different websockets are created in the backend
# but:
# - we can also assign the websocket to different, separate, logical collections
# - for example: websockets differentiated by uids
# - for example: websockets differentiated by cids
# so we can have multiple websocket managers, one for each id type and store the websockets as sets per id
# e.g. one for uids, one for cids, etc.
# each manager receives a message with id or ids, and handles it accordingly
# in general, each manager should cooperate with Redis using pub/sub
# to notify other app instances (peers) about the received messages
# in case the app instance that received the message doesn't contain the appropriate id
# e.g. one app instance receives a message for user with uid2, but uid2 is stored on another app instance
# but separate managers would make it harder to handle the lifecycle of a websocket
# so instead, one manager is used here for handling multiple logical collections of websocket connections


@unique
class WebSocketNamespace(StrEnum):
    USERS = "users"


class WebSocketConnManager:
    def __init__(
        self,
        id_to_websockets_namespaces: dict[WebSocketNamespace, dict[UUID4, set[WebSocket]]]
        | None = None,
    ) -> None:
        # for example:
        # id_to_websockets_namespaces = {
        #     "users": {uid1: {WebSocket1, WebSocket2}, uid2: {WebSocket3}},
        #     "chats": {cid1: {WebSocket2}, cid2: {WebSocket1, WebSocket2, WebSocket3}},
        #     ...
        # }

        self.id_to_websockets_namespaces: dict[WebSocketNamespace, dict[UUID4, set[WebSocket]]] = {
            namespace: {} for namespace in WebSocketNamespace
        }
        self.websockets: set[WebSocket] = set()

        if id_to_websockets_namespaces is not None:
            self.id_to_websockets_namespaces.update(id_to_websockets_namespaces)
            self.websockets = {
                ws
                for id_to_websockets in self.id_to_websockets_namespaces.values()
                for websockets in id_to_websockets.values()
                for ws in websockets
            }

    async def accept_add(
        self,
        unique_id: UUID4,
        websocket: WebSocket,
        namespaces: list[WebSocketNamespace],
    ) -> None:
        await websocket.accept()

        for namespace in namespaces:
            if namespace not in self.id_to_websockets_namespaces:
                self.id_to_websockets_namespaces[namespace] = {}
            if unique_id not in self.id_to_websockets_namespaces[namespace]:
                self.id_to_websockets_namespaces[namespace][unique_id] = set()
            self.id_to_websockets_namespaces[namespace][unique_id].add(websocket)

        self.websockets.add(websocket)

    async def notify_namespace(
        self,
        namespace: WebSocketNamespace,
        message: ServerToClientWebSocketMessage,
        target_ids: set[UUID4] | None = None,
    ) -> None:
        if namespace not in self.id_to_websockets_namespaces:
            raise ValueError("Unknown namespace")
        id_to_websockets = self.id_to_websockets_namespaces[namespace]
        # if target_ids is None, then notify everyone in the namespace
        target_websockets = {
            websocket
            for unique_id, websockets in id_to_websockets.items()
            if target_ids is None or unique_id in target_ids
            for websocket in websockets
        }
        for websocket in target_websockets:
            try:
                await websocket.send_text(message.to_json())
            except WebSocketDisconnect:
                # the client can disconnect just before the server sends
                self.remove_websocket(websocket, clean_set=True)

    def exists_in_any_namespace(self, websocket: WebSocket) -> bool:
        return any(
            websocket in websockets
            for id_to_websockets in self.id_to_websockets_namespaces.values()
            for websockets in id_to_websockets.values()
        )

    def remove(
        self,
        unique_id: UUID4,
        websocket: WebSocket,
        namespaces: list[WebSocketNamespace],
        *,
        clean_set: bool,
    ) -> None:
        for namespace in namespaces:
            id_to_websockets = self.id_to_websockets_namespaces.get(namespace)
            if id_to_websockets is None:
                continue

            websockets = id_to_websockets.get(unique_id)
            if websockets is None:
                continue

            websockets.discard(websocket)
            if not websockets:
                del id_to_websockets[unique_id]

        if clean_set and not self.exists_in_any_namespace(websocket):
            self.websockets.discard(websocket)

    def remove_id(self, unique_id: UUID4, *, clean_set: bool) -> None:
        disconnected_web_sockets: set[WebSocket] = set()

        for id_to_websockets in self.id_to_websockets_namespaces.values():
            if unique_id in id_to_websockets:
                disconnected_web_sockets.update(id_to_websockets[unique_id])
                del id_to_websockets[unique_id]

        if clean_set:
            for websocket in disconnected_web_sockets:
                if not self.exists_in_any_namespace(websocket):
                    self.websockets.discard(websocket)

    def remove_websocket(self, websocket: WebSocket, *, clean_set: bool) -> None:
        for id_to_websockets in self.id_to_websockets_namespaces.values():
            for unique_id, websockets in list(id_to_websockets.items()):
                websockets.discard(websocket)
                if not websockets:
                    del id_to_websockets[unique_id]

        if clean_set and not self.exists_in_any_namespace(websocket):
            self.websockets.discard(websocket)


class PublisMessageFormatError(Exception):
    def __init__(self, msg: str):
        self.msg = msg


class ReceiveMessageFormatError(Exception):
    def __init__(self, msg: str):
        self.msg = msg


class NoneMessageFormatError(Exception):
    def __init__(self, msg: str):
        self.msg = msg


class WebSocketMessage(BaseModel, ABC):
    # to be overriden by specific types of messages
    kind: str

    # to be overriden by specific types of messages
    namespace: WebSocketNamespace

    # to be overriden by specific types of messages
    payload: Any

    # # to be overriden by specific types of messages
    @abstractmethod
    async def handle(self, **kwargs: Any) -> Any: ...

    @staticmethod
    def verify_websocket_conn_manager(**kwargs: Any) -> WebSocketConnManager:
        websocket_conn_manager = kwargs.get("ws_conn_manager")
        if websocket_conn_manager is None:
            raise ValueError("Received None as websocket connection manager (expected not-None)")
        if not isinstance(websocket_conn_manager, WebSocketConnManager):
            raise TypeError(
                "Received unknown type as websocket connection manager (expected WebSocketConnManager)"
            )
        return websocket_conn_manager

    @staticmethod
    def verify_async_session_maker(**kwargs: Any) -> async_sessionmaker[AsyncSession]:
        async_session_maker = kwargs.get("asession_maker")
        if async_session_maker is None:
            raise ValueError("Received None as async session maker (expected not-None)")
        if not isinstance(async_session_maker, async_sessionmaker) or not issubclass(
            async_session_maker.class_, AsyncSession
        ):
            raise TypeError(
                "Received unknown type as async session maker (expected async_sessionmaker[AsyncSession])"
            )
        return async_session_maker

    @staticmethod
    def get_common_deps(
        **kwargs: Any,
    ) -> tuple[WebSocketConnManager, async_sessionmaker[AsyncSession]]:
        manager = WebSocketMessage.verify_websocket_conn_manager(**kwargs)
        maker = WebSocketMessage.verify_async_session_maker(**kwargs)
        return manager, maker


class UserDisconnectedMessage(WebSocketMessage):
    kind: Literal["user_disconnected"] = "user_disconnected"
    namespace: Literal[WebSocketNamespace.USERS] = WebSocketNamespace.USERS
    payload: UUID4

    async def handle(self, **kwargs: Any) -> None:
        websocket_conn_manager, async_session_maker = WebSocketMessage.get_common_deps(**kwargs)
        async with async_session_maker() as asession:
            chat_ids = await cs.get_all_chats_of_user(asession, self.payload)
            recipient_ids: set[UUID4] = set()
            for chat in chat_ids:
                chat_participants = await cs.get_all_chat_participants(asession, chat.cid)
                recipient_ids.update(participant.uid for participant in chat_participants)
            recipient_ids.discard(self.payload)  # don't notify the disconnecting user
            if recipient_ids:
                await websocket_conn_manager.notify_namespace(
                    self.namespace, ServerToClientWebSocketMessage.wrap(self), recipient_ids
                )


class ChatMessageCreateOut(WebSocketMessage):
    kind: Literal["chat_message_create_out"] = "chat_message_create_out"
    namespace: Literal[WebSocketNamespace.USERS] = WebSocketNamespace.USERS
    payload: MessageOut

    async def handle(self, **kwargs: Any) -> None:
        websocket_conn_manager, async_session_maker = WebSocketMessage.get_common_deps(**kwargs)
        async with async_session_maker() as asession:
            chat_participants = await cs.get_all_chat_participants(asession, self.payload.cid)
            await websocket_conn_manager.notify_namespace(
                self.namespace,
                ServerToClientWebSocketMessage.wrap(self),
                {participant.uid for participant in chat_participants},
            )


# how this would look like
# if we wanted to use websocket endpoint instead of http endpoint for creating chat messages
# it includes connecting to the database from within the websocket flow
# the following model only needs to be registered as one of client-to-server types and voila
# the client only has to send to the backend the message according to the following model and it's handled automatically
class ChatMessageCreateIn(WebSocketMessage):
    kind: Literal["chat_message_create_in"] = "chat_message_create_in"
    namespace: Literal[WebSocketNamespace.USERS] = WebSocketNamespace.USERS
    payload: MessageIn

    async def handle(self, **kwargs: Any) -> ChatMessageCreateOut:
        _, async_session_maker = WebSocketMessage.get_common_deps(**kwargs)
        uid: UUID4 = kwargs["uid"]  # automatically raises KeyError
        async with async_session_maker() as asession:
            if (uid == self.payload.uid) and (
                await cs.is_user_a_chat_participant(asession, self.payload.uid, self.payload.cid)
            ):
                payload_out = await cs.create_chat_message(asession, self.payload)
                return ChatMessageCreateOut(payload=payload_out)
            raise UnauthorizedError


class WebSocketErrorMessage(WebSocketMessage):
    kind: Literal["error"] = "error"
    namespace: Literal[WebSocketNamespace.USERS] = WebSocketNamespace.USERS
    payload: str

    async def handle(self, **kwargs: Any) -> None:
        # delete only the local reference and silence unused variable warning
        del kwargs


# handlers of these types may return None or sth else
type ClientToServerWebSocketMessageType = ChatMessageCreateIn

# handlers of these types should always return None
type ServerToServerWebSocketMessageType = UserDisconnectedMessage | ChatMessageCreateOut

# handlers of these types should always return None
type ServerToClientWebSocketMessageType = (
    UserDisconnectedMessage | ChatMessageCreateOut | WebSocketErrorMessage
)


class ClientToServerWebSocketMessage(BaseModel):
    message: Annotated[ClientToServerWebSocketMessageType, Field(discriminator="kind")]

    @classmethod
    def wrap(cls, message: ClientToServerWebSocketMessageType) -> Self:
        return cls(message=message)

    @classmethod
    def from_json(cls, serialized: str) -> Self:
        return cls.model_validate_json(serialized, extra="forbid")

    def to_json(self) -> str:
        return self.model_dump_json()


class ServerToServerWebSocketMessage(BaseModel):
    message: Annotated[ServerToServerWebSocketMessageType, Field(discriminator="kind")]

    @classmethod
    def wrap(cls, message: ServerToServerWebSocketMessageType) -> Self:
        return cls(message=message)

    @classmethod
    def from_json(cls, serialized: str) -> Self:
        return cls.model_validate_json(serialized, extra="forbid")

    def to_json(self) -> str:
        return self.model_dump_json()


class ServerToClientWebSocketMessage(BaseModel):
    message: Annotated[ServerToClientWebSocketMessageType, Field(discriminator="kind")]

    @classmethod
    def wrap(cls, message: ServerToClientWebSocketMessageType) -> Self:
        return cls(message=message)

    @classmethod
    def from_json(cls, serialized: str) -> Self:
        return cls.model_validate_json(serialized, extra="forbid")

    def to_json(self) -> str:
        return self.model_dump_json()
