import pytest
from faker import Faker
from fastapi import status
from fbsa.types import AsyncFactory
from httpx import AsyncClient

from tests.conftest import _auth_headers
from untitled_python_project_1.chats.models import Chat, ChatsUsers, ChatType
from untitled_python_project_1.chats.schemas import ChatsUsersOut
from untitled_python_project_1.users.models import User
from untitled_python_project_1.users.schemas import UserOut


@pytest.mark.asyncio(loop_scope="function")
async def test_get_chat_users_success(
    async_client_no_lifespan: AsyncClient,
    async_user_factory: AsyncFactory[User],
    async_chat_factory: AsyncFactory[Chat],
    async_chats_users_factory: AsyncFactory[ChatsUsers],
) -> None:
    participant = await async_user_factory()
    other_participant = await async_user_factory()
    chat = await async_chat_factory(type=ChatType.GROUP, name="Group")

    await async_chats_users_factory(chat=chat, user=participant)
    await async_chats_users_factory(chat=chat, user=other_participant)

    response = await async_client_no_lifespan.get(
        f"/chats/users/{chat.cid}", headers=_auth_headers(participant.uid)
    )

    assert response.status_code == status.HTTP_200_OK

    actual = [UserOut.model_validate(user) for user in response.json()]
    expected = [
        UserOut.model_validate(participant),
        UserOut.model_validate(other_participant),
    ]

    assert sorted(actual, key=lambda user: user.uid) == sorted(expected, key=lambda user: user.uid)


@pytest.mark.asyncio(loop_scope="function")
async def test_get_chat_users_not_participant(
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
        f"/chats/users/{chat.cid}", headers=_auth_headers(outsider.uid)
    )

    assert response.status_code == status.HTTP_401_UNAUTHORIZED
    assert response.json()["detail"] == "Unauthorized access"


@pytest.mark.asyncio(loop_scope="function")
async def test_get_chat_users_requires_authentication(
    async_client_no_lifespan: AsyncClient,
    faker: Faker,
) -> None:
    fake_cid = faker.uuid4(cast_to=None)

    response = await async_client_no_lifespan.get(f"/chats/users/{fake_cid}")

    assert response.status_code == status.HTTP_401_UNAUTHORIZED
    assert response.json()["detail"] == "Not authenticated"


@pytest.mark.asyncio(loop_scope="function")
async def test_add_chat_user_success(
    async_client_no_lifespan: AsyncClient,
    async_user_factory: AsyncFactory[User],
    async_chat_factory: AsyncFactory[Chat],
    async_chats_users_factory: AsyncFactory[ChatsUsers],
) -> None:
    requester = await async_user_factory()
    added_user = await async_user_factory()
    chat = await async_chat_factory(type=ChatType.GROUP, name="Group")
    await async_chats_users_factory(chat=chat, user=requester)

    response = await async_client_no_lifespan.post(
        "/chats/users/",
        headers=_auth_headers(requester.uid),
        json={"cid": str(chat.cid), "uid": str(added_user.uid)},
    )

    assert response.status_code == status.HTTP_201_CREATED

    chats_users_out = ChatsUsersOut.model_validate(response.json())

    assert chats_users_out.cid == chat.cid
    assert chats_users_out.uid == added_user.uid


@pytest.mark.asyncio(loop_scope="function")
async def test_add_chat_user_chat_not_found(
    async_client_no_lifespan: AsyncClient,
    async_user_factory: AsyncFactory[User],
    faker: Faker,
) -> None:
    requester = await async_user_factory()
    target = await async_user_factory()
    fake_cid = faker.uuid4(cast_to=None)

    response = await async_client_no_lifespan.post(
        "/chats/users/",
        headers=_auth_headers(requester.uid),
        json={"cid": str(fake_cid), "uid": str(target.uid)},
    )

    assert response.status_code == status.HTTP_404_NOT_FOUND
    assert response.json()["detail"] == (
        f"Chat with cid {fake_cid} not found in the chat database."
    )


@pytest.mark.asyncio(loop_scope="function")
async def test_add_chat_user_requires_authentication(
    async_client_no_lifespan: AsyncClient,
    faker: Faker,
) -> None:
    fake_cid = faker.uuid4(cast_to=None)
    fake_uid = faker.uuid4(cast_to=None)

    response = await async_client_no_lifespan.post(
        "/chats/users/",
        json={"cid": str(fake_cid), "uid": str(fake_uid)},
    )

    assert response.status_code == status.HTTP_401_UNAUTHORIZED
    assert response.json()["detail"] == "Not authenticated"


@pytest.mark.asyncio(loop_scope="function")
async def test_add_chat_user_requester_not_participant(
    async_client_no_lifespan: AsyncClient,
    async_user_factory: AsyncFactory[User],
    async_chat_factory: AsyncFactory[Chat],
) -> None:
    requester = await async_user_factory()
    target = await async_user_factory()
    chat = await async_chat_factory(type=ChatType.GROUP, name="Group")

    response = await async_client_no_lifespan.post(
        "/chats/users/",
        headers=_auth_headers(requester.uid),
        json={"cid": str(chat.cid), "uid": str(target.uid)},
    )

    assert response.status_code == status.HTTP_401_UNAUTHORIZED
    assert response.json()["detail"] == "Unauthorized access"


@pytest.mark.asyncio(loop_scope="function")
async def test_add_chat_user_target_not_found(
    async_client_no_lifespan: AsyncClient,
    async_user_factory: AsyncFactory[User],
    async_chat_factory: AsyncFactory[Chat],
    async_chats_users_factory: AsyncFactory[ChatsUsers],
    faker: Faker,
) -> None:
    requester = await async_user_factory()
    chat = await async_chat_factory(type=ChatType.GROUP, name="Group")
    await async_chats_users_factory(chat=chat, user=requester)

    fake_uid = faker.uuid4(cast_to=None)

    response = await async_client_no_lifespan.post(
        "/chats/users/",
        headers=_auth_headers(requester.uid),
        json={"cid": str(chat.cid), "uid": str(fake_uid)},
    )

    assert response.status_code == status.HTTP_404_NOT_FOUND
    assert response.json()["detail"] == (
        f"User with uid {fake_uid} not found in the user database."
    )


@pytest.mark.asyncio(loop_scope="function")
async def test_add_chat_user_already_participant(
    async_client_no_lifespan: AsyncClient,
    async_user_factory: AsyncFactory[User],
    async_chat_factory: AsyncFactory[Chat],
    async_chats_users_factory: AsyncFactory[ChatsUsers],
) -> None:
    requester = await async_user_factory()
    target = await async_user_factory()
    chat = await async_chat_factory(type=ChatType.GROUP, name="Group")

    await async_chats_users_factory(chat=chat, user=requester)
    await async_chats_users_factory(chat=chat, user=target)

    response = await async_client_no_lifespan.post(
        "/chats/users/",
        headers=_auth_headers(requester.uid),
        json={"cid": str(chat.cid), "uid": str(target.uid)},
    )

    assert response.status_code == status.HTTP_409_CONFLICT
    assert response.json()["detail"] == "User is already a participant in this chat"


@pytest.mark.asyncio(loop_scope="function")
async def test_remove_chat_user_success(
    async_client_no_lifespan: AsyncClient,
    async_user_factory: AsyncFactory[User],
    async_chat_factory: AsyncFactory[Chat],
    async_chats_users_factory: AsyncFactory[ChatsUsers],
) -> None:
    requester = await async_user_factory()
    removed = await async_user_factory()
    chat = await async_chat_factory(type=ChatType.GROUP, name="Group")

    await async_chats_users_factory(chat=chat, user=requester)
    await async_chats_users_factory(chat=chat, user=removed)

    response = await async_client_no_lifespan.delete(
        f"/chats/users/{chat.cid}/{removed.uid}",
        headers=_auth_headers(requester.uid),
    )

    assert response.status_code == status.HTTP_200_OK

    chats_users_out = ChatsUsersOut.model_validate(response.json())

    assert chats_users_out.cid == chat.cid
    assert chats_users_out.uid == removed.uid


@pytest.mark.asyncio(loop_scope="function")
async def test_remove_chat_user_chat_not_found(
    async_client_no_lifespan: AsyncClient,
    async_user_factory: AsyncFactory[User],
    faker: Faker,
) -> None:
    requester = await async_user_factory()
    target_uid = faker.uuid4(cast_to=None)
    fake_cid = faker.uuid4(cast_to=None)

    response = await async_client_no_lifespan.delete(
        f"/chats/users/{fake_cid}/{target_uid}",
        headers=_auth_headers(requester.uid),
    )

    assert response.status_code == status.HTTP_404_NOT_FOUND
    assert response.json()["detail"] == (
        f"Chat with cid {fake_cid} not found in the chat database."
    )


@pytest.mark.asyncio(loop_scope="function")
async def test_remove_chat_user_requires_authentication(
    async_client_no_lifespan: AsyncClient,
    faker: Faker,
) -> None:
    fake_cid = faker.uuid4(cast_to=None)
    fake_uid = faker.uuid4(cast_to=None)

    response = await async_client_no_lifespan.delete(f"/chats/users/{fake_cid}/{fake_uid}")

    assert response.status_code == status.HTTP_401_UNAUTHORIZED
    assert response.json()["detail"] == "Not authenticated"


@pytest.mark.asyncio(loop_scope="function")
async def test_remove_chat_user_requester_not_participant(
    async_client_no_lifespan: AsyncClient,
    async_user_factory: AsyncFactory[User],
    async_chat_factory: AsyncFactory[Chat],
) -> None:
    requester = await async_user_factory()
    target = await async_user_factory()
    chat = await async_chat_factory(type=ChatType.GROUP, name="Group")

    response = await async_client_no_lifespan.delete(
        f"/chats/users/{chat.cid}/{target.uid}",
        headers=_auth_headers(requester.uid),
    )

    assert response.status_code == status.HTTP_401_UNAUTHORIZED
    assert response.json()["detail"] == "Unauthorized access"


@pytest.mark.asyncio(loop_scope="function")
async def test_remove_chat_user_not_participant(
    async_client_no_lifespan: AsyncClient,
    async_user_factory: AsyncFactory[User],
    async_chat_factory: AsyncFactory[Chat],
    async_chats_users_factory: AsyncFactory[ChatsUsers],
) -> None:
    requester = await async_user_factory()
    target = await async_user_factory()
    chat = await async_chat_factory(type=ChatType.GROUP, name="Group")
    await async_chats_users_factory(chat=chat, user=requester)

    response = await async_client_no_lifespan.delete(
        f"/chats/users/{chat.cid}/{target.uid}",
        headers=_auth_headers(requester.uid),
    )

    assert response.status_code == status.HTTP_404_NOT_FOUND
    assert response.json()["detail"] == "User is not a participant in this chat"
