import pytest
from faker import Faker
from fastapi import status
from fbsa.types import AsyncFactory
from httpx import AsyncClient

from tests.conftest import _auth_headers
from untitled_python_project_1.chats.models import Chat, ChatsUsers, ChatType, Message
from untitled_python_project_1.chats.schemas import MessageOut
from untitled_python_project_1.users.models import User


@pytest.mark.asyncio(loop_scope="function")
async def test_get_chat_messages_success(
    async_client_no_lifespan: AsyncClient,
    async_user_factory: AsyncFactory[User],
    async_chat_factory: AsyncFactory[Chat],
    async_chats_users_factory: AsyncFactory[ChatsUsers],
    async_message_factory: AsyncFactory[Message],
) -> None:
    user = await async_user_factory()
    chat = await async_chat_factory(type=ChatType.GROUP, name="Group")

    await async_chats_users_factory(chat=chat, user=user)

    first = await async_message_factory(chat=chat, user=user, content="First")
    second = await async_message_factory(chat=chat, user=user, content="Second")

    response = await async_client_no_lifespan.get(
        f"/chats/messages/{chat.cid}", headers=_auth_headers(user.uid)
    )

    assert response.status_code == status.HTTP_200_OK

    actual = [MessageOut.model_validate(message) for message in response.json()]
    expected = [MessageOut.model_validate(first), MessageOut.model_validate(second)]

    assert actual == expected


@pytest.mark.asyncio(loop_scope="function")
async def test_get_chat_messages_not_participant(
    async_client_no_lifespan: AsyncClient,
    async_user_factory: AsyncFactory[User],
    async_chat_factory: AsyncFactory[Chat],
    async_chats_users_factory: AsyncFactory[ChatsUsers],
) -> None:
    participant = await async_user_factory()
    outsider = await async_user_factory()
    chat = await async_chat_factory(type=ChatType.GROUP, name="Group")
    await async_chats_users_factory(chat=chat, user=participant)

    response = await async_client_no_lifespan.get(
        f"/chats/messages/{chat.cid}", headers=_auth_headers(outsider.uid)
    )

    assert response.status_code == status.HTTP_401_UNAUTHORIZED
    assert response.json()["detail"] == "Unauthorized access"


@pytest.mark.asyncio(loop_scope="function")
async def test_get_chat_messages_requires_authentication(
    async_client_no_lifespan: AsyncClient,
    faker: Faker,
) -> None:
    fake_cid = faker.uuid4(cast_to=None)

    response = await async_client_no_lifespan.get(f"/chats/messages/{fake_cid}")

    assert response.status_code == status.HTTP_401_UNAUTHORIZED
    assert response.json()["detail"] == "Not authenticated"


@pytest.mark.asyncio(loop_scope="function")
async def test_create_chat_message_success(
    async_client_no_lifespan: AsyncClient,
    async_user_factory: AsyncFactory[User],
    async_chat_factory: AsyncFactory[Chat],
    async_chats_users_factory: AsyncFactory[ChatsUsers],
) -> None:
    user = await async_user_factory()
    chat = await async_chat_factory(type=ChatType.GROUP, name="Group")
    await async_chats_users_factory(chat=chat, user=user)

    response = await async_client_no_lifespan.post(
        "/chats/messages/",
        headers=_auth_headers(user.uid),
        json={"cid": str(chat.cid), "uid": str(user.uid), "content": "Hello"},
    )

    assert response.status_code == status.HTTP_201_CREATED

    message = MessageOut.model_validate(response.json())

    assert message.cid == chat.cid
    assert message.uid == user.uid
    assert message.content == "Hello"


@pytest.mark.asyncio(loop_scope="function")
async def test_create_chat_message_requires_authentication(
    async_client_no_lifespan: AsyncClient,
    faker: Faker,
) -> None:
    fake_cid = faker.uuid4(cast_to=None)
    fake_uid = faker.uuid4(cast_to=None)

    response = await async_client_no_lifespan.post(
        "/chats/messages/",
        json={"cid": str(fake_cid), "uid": str(fake_uid), "content": "Hello"},
    )

    assert response.status_code == status.HTTP_401_UNAUTHORIZED
    assert response.json()["detail"] == "Not authenticated"


@pytest.mark.asyncio(loop_scope="function")
async def test_create_chat_message_rejects_different_user(
    async_client_no_lifespan: AsyncClient,
    async_user_factory: AsyncFactory[User],
    async_chat_factory: AsyncFactory[Chat],
    async_chats_users_factory: AsyncFactory[ChatsUsers],
) -> None:
    user = await async_user_factory()
    other_user = await async_user_factory()
    chat = await async_chat_factory(type=ChatType.GROUP, name="Group")
    await async_chats_users_factory(chat=chat, user=user)

    response = await async_client_no_lifespan.post(
        "/chats/messages/",
        headers=_auth_headers(user.uid),
        json={"cid": str(chat.cid), "uid": str(other_user.uid), "content": "Hello"},
    )

    assert response.status_code == status.HTTP_401_UNAUTHORIZED
    assert response.json()["detail"] == "Unauthorized access"


@pytest.mark.asyncio(loop_scope="function")
async def test_create_chat_message_not_participant(
    async_client_no_lifespan: AsyncClient,
    async_user_factory: AsyncFactory[User],
    async_chat_factory: AsyncFactory[Chat],
) -> None:
    user = await async_user_factory()
    chat = await async_chat_factory(type=ChatType.GROUP, name="Group")

    response = await async_client_no_lifespan.post(
        "/chats/messages/",
        headers=_auth_headers(user.uid),
        json={"cid": str(chat.cid), "uid": str(user.uid), "content": "Hello"},
    )

    assert response.status_code == status.HTTP_401_UNAUTHORIZED
    assert response.json()["detail"] == "Unauthorized access"


@pytest.mark.parametrize("content", ["", "   "], ids=["empty", "blank"])
@pytest.mark.asyncio(loop_scope="function")
async def test_create_chat_message_rejects_invalid_content(
    content: str,
    async_client_no_lifespan: AsyncClient,
    async_user_factory: AsyncFactory[User],
    async_chat_factory: AsyncFactory[Chat],
    async_chats_users_factory: AsyncFactory[ChatsUsers],
) -> None:
    user = await async_user_factory()
    chat = await async_chat_factory(type=ChatType.GROUP, name="Group")
    await async_chats_users_factory(chat=chat, user=user)

    response = await async_client_no_lifespan.post(
        "/chats/messages/",
        headers=_auth_headers(user.uid),
        json={"cid": str(chat.cid), "uid": str(user.uid), "content": content},
    )

    assert response.status_code == status.HTTP_422_UNPROCESSABLE_CONTENT


@pytest.mark.asyncio(loop_scope="function")
async def test_update_chat_message_success(
    async_client_no_lifespan: AsyncClient,
    async_user_factory: AsyncFactory[User],
    async_chat_factory: AsyncFactory[Chat],
    async_chats_users_factory: AsyncFactory[ChatsUsers],
    async_message_factory: AsyncFactory[Message],
) -> None:
    user = await async_user_factory()
    chat = await async_chat_factory(type=ChatType.GROUP, name="Group")

    await async_chats_users_factory(chat=chat, user=user)

    message = await async_message_factory(chat=chat, user=user, content="Before")

    response = await async_client_no_lifespan.put(
        f"/chats/messages/{chat.cid}/{message.mid}",
        headers=_auth_headers(user.uid),
        json={"content": "After"},
    )

    assert response.status_code == status.HTTP_200_OK

    updated = MessageOut.model_validate(response.json())

    assert updated.mid == message.mid
    assert updated.content == "After"
    assert updated.modified_at is not None


@pytest.mark.asyncio(loop_scope="function")
async def test_update_chat_message_not_participant(
    async_client_no_lifespan: AsyncClient,
    async_user_factory: AsyncFactory[User],
    async_chat_factory: AsyncFactory[Chat],
    async_message_factory: AsyncFactory[Message],
) -> None:
    author = await async_user_factory()
    outsider = await async_user_factory()
    chat = await async_chat_factory(type=ChatType.GROUP, name="Group")
    message = await async_message_factory(chat=chat, user=author, content="Before")

    response = await async_client_no_lifespan.put(
        f"/chats/messages/{chat.cid}/{message.mid}",
        headers=_auth_headers(outsider.uid),
        json={"content": "After"},
    )

    assert response.status_code == status.HTTP_401_UNAUTHORIZED
    assert response.json()["detail"] == "Unauthorized access"


@pytest.mark.asyncio(loop_scope="function")
async def test_update_chat_message_not_found(
    async_client_no_lifespan: AsyncClient,
    async_user_factory: AsyncFactory[User],
    async_chat_factory: AsyncFactory[Chat],
    async_chats_users_factory: AsyncFactory[ChatsUsers],
) -> None:
    user = await async_user_factory()
    chat = await async_chat_factory(type=ChatType.GROUP, name="Group")
    await async_chats_users_factory(chat=chat, user=user)

    response = await async_client_no_lifespan.put(
        f"/chats/messages/{chat.cid}/999999999",
        headers=_auth_headers(user.uid),
        json={"content": "After"},
    )

    assert response.status_code == status.HTTP_404_NOT_FOUND
    assert response.json()["detail"] == "Message not found"


@pytest.mark.asyncio(loop_scope="function")
async def test_update_chat_message_requires_authentication(
    async_client_no_lifespan: AsyncClient,
    faker: Faker,
) -> None:
    fake_cid = faker.uuid4(cast_to=None)

    response = await async_client_no_lifespan.put(
        f"/chats/messages/{fake_cid}/1",
        json={"content": "After"},
    )

    assert response.status_code == status.HTTP_401_UNAUTHORIZED
    assert response.json()["detail"] == "Not authenticated"


@pytest.mark.parametrize("content", ["", "   "], ids=["empty", "blank"])
@pytest.mark.asyncio(loop_scope="function")
async def test_update_chat_message_rejects_invalid_content(
    content: str,
    async_client_no_lifespan: AsyncClient,
    async_user_factory: AsyncFactory[User],
    async_chat_factory: AsyncFactory[Chat],
) -> None:
    user = await async_user_factory()
    chat = await async_chat_factory(type=ChatType.GROUP, name="Group")

    response = await async_client_no_lifespan.put(
        f"/chats/messages/{chat.cid}/1",
        headers=_auth_headers(user.uid),
        json={"content": content},
    )

    assert response.status_code == status.HTTP_422_UNPROCESSABLE_CONTENT


@pytest.mark.asyncio(loop_scope="function")
async def test_update_chat_message_wrong_chat(
    async_client_no_lifespan: AsyncClient,
    async_user_factory: AsyncFactory[User],
    async_chat_factory: AsyncFactory[Chat],
    async_chats_users_factory: AsyncFactory[ChatsUsers],
    async_message_factory: AsyncFactory[Message],
) -> None:
    user = await async_user_factory()
    chat = await async_chat_factory(type=ChatType.GROUP, name="Group")
    other_chat = await async_chat_factory(type=ChatType.GROUP, name="Other")

    await async_chats_users_factory(chat=chat, user=user)
    await async_chats_users_factory(chat=other_chat, user=user)

    message = await async_message_factory(chat=other_chat, user=user, content="Before")

    response = await async_client_no_lifespan.put(
        f"/chats/messages/{chat.cid}/{message.mid}",
        headers=_auth_headers(user.uid),
        json={"content": "After"},
    )

    assert response.status_code == status.HTTP_404_NOT_FOUND
    assert response.json()["detail"] == "Message not found"


@pytest.mark.asyncio(loop_scope="function")
async def test_update_chat_message_wrong_author(
    async_client_no_lifespan: AsyncClient,
    async_user_factory: AsyncFactory[User],
    async_chat_factory: AsyncFactory[Chat],
    async_chats_users_factory: AsyncFactory[ChatsUsers],
    async_message_factory: AsyncFactory[Message],
) -> None:
    author = await async_user_factory()
    requester = await async_user_factory()
    chat = await async_chat_factory(type=ChatType.GROUP, name="Group")

    await async_chats_users_factory(chat=chat, user=author)
    await async_chats_users_factory(chat=chat, user=requester)

    message = await async_message_factory(chat=chat, user=author, content="Before")

    response = await async_client_no_lifespan.put(
        f"/chats/messages/{chat.cid}/{message.mid}",
        headers=_auth_headers(requester.uid),
        json={"content": "After"},
    )

    assert response.status_code == status.HTTP_401_UNAUTHORIZED
    assert response.json()["detail"] == "Unauthorized access"


@pytest.mark.asyncio(loop_scope="function")
async def test_delete_chat_message_success(
    async_client_no_lifespan: AsyncClient,
    async_user_factory: AsyncFactory[User],
    async_chat_factory: AsyncFactory[Chat],
    async_chats_users_factory: AsyncFactory[ChatsUsers],
    async_message_factory: AsyncFactory[Message],
) -> None:
    user = await async_user_factory()
    chat = await async_chat_factory(type=ChatType.GROUP, name="Group")

    await async_chats_users_factory(chat=chat, user=user)

    message = await async_message_factory(chat=chat, user=user, content="Delete me")

    response = await async_client_no_lifespan.delete(
        f"/chats/messages/{chat.cid}/{message.mid}",
        headers=_auth_headers(user.uid),
    )

    assert response.status_code == status.HTTP_200_OK
    assert MessageOut.model_validate(response.json()) == MessageOut.model_validate(message)


@pytest.mark.asyncio(loop_scope="function")
async def test_delete_chat_message_not_participant(
    async_client_no_lifespan: AsyncClient,
    async_user_factory: AsyncFactory[User],
    async_chat_factory: AsyncFactory[Chat],
    async_message_factory: AsyncFactory[Message],
) -> None:
    author = await async_user_factory()
    outsider = await async_user_factory()
    chat = await async_chat_factory(type=ChatType.GROUP, name="Group")
    message = await async_message_factory(chat=chat, user=author, content="Keep")

    response = await async_client_no_lifespan.delete(
        f"/chats/messages/{chat.cid}/{message.mid}",
        headers=_auth_headers(outsider.uid),
    )

    assert response.status_code == status.HTTP_401_UNAUTHORIZED
    assert response.json()["detail"] == "Unauthorized access"


@pytest.mark.asyncio(loop_scope="function")
async def test_delete_chat_message_not_found(
    async_client_no_lifespan: AsyncClient,
    async_user_factory: AsyncFactory[User],
    async_chat_factory: AsyncFactory[Chat],
    async_chats_users_factory: AsyncFactory[ChatsUsers],
) -> None:
    user = await async_user_factory()
    chat = await async_chat_factory(type=ChatType.GROUP, name="Group")
    await async_chats_users_factory(chat=chat, user=user)

    response = await async_client_no_lifespan.delete(
        f"/chats/messages/{chat.cid}/999999999",
        headers=_auth_headers(user.uid),
    )

    assert response.status_code == status.HTTP_404_NOT_FOUND
    assert response.json()["detail"] == "Message not found"


@pytest.mark.asyncio(loop_scope="function")
async def test_delete_chat_message_requires_authentication(
    async_client_no_lifespan: AsyncClient,
    faker: Faker,
) -> None:
    fake_cid = faker.uuid4(cast_to=None)

    response = await async_client_no_lifespan.delete(f"/chats/messages/{fake_cid}/1")

    assert response.status_code == status.HTTP_401_UNAUTHORIZED
    assert response.json()["detail"] == "Not authenticated"


@pytest.mark.asyncio(loop_scope="function")
async def test_delete_chat_message_wrong_chat(
    async_client_no_lifespan: AsyncClient,
    async_user_factory: AsyncFactory[User],
    async_chat_factory: AsyncFactory[Chat],
    async_chats_users_factory: AsyncFactory[ChatsUsers],
    async_message_factory: AsyncFactory[Message],
) -> None:
    user = await async_user_factory()
    chat = await async_chat_factory(type=ChatType.GROUP, name="Group")
    other_chat = await async_chat_factory(type=ChatType.GROUP, name="Other")

    await async_chats_users_factory(chat=chat, user=user)
    await async_chats_users_factory(chat=other_chat, user=user)

    message = await async_message_factory(chat=other_chat, user=user, content="Keep")

    response = await async_client_no_lifespan.delete(
        f"/chats/messages/{chat.cid}/{message.mid}",
        headers=_auth_headers(user.uid),
    )

    assert response.status_code == status.HTTP_404_NOT_FOUND
    assert response.json()["detail"] == "Message not found"


@pytest.mark.asyncio(loop_scope="function")
async def test_delete_chat_message_wrong_author(
    async_client_no_lifespan: AsyncClient,
    async_user_factory: AsyncFactory[User],
    async_chat_factory: AsyncFactory[Chat],
    async_chats_users_factory: AsyncFactory[ChatsUsers],
    async_message_factory: AsyncFactory[Message],
) -> None:
    author = await async_user_factory()
    requester = await async_user_factory()
    chat = await async_chat_factory(type=ChatType.GROUP, name="Group")

    await async_chats_users_factory(chat=chat, user=author)
    await async_chats_users_factory(chat=chat, user=requester)

    message = await async_message_factory(chat=chat, user=author, content="Keep")

    response = await async_client_no_lifespan.delete(
        f"/chats/messages/{chat.cid}/{message.mid}",
        headers=_auth_headers(requester.uid),
    )

    assert response.status_code == status.HTTP_401_UNAUTHORIZED
    assert response.json()["detail"] == "Unauthorized access"
