import asyncio
from typing import Literal

import pytest
from faker import Faker
from fastapi import status
from fbsa.types import AsyncFactory
from httpx import AsyncClient

from tests.conftest import _auth_headers
from untitled_python_project_1.chats.models import Chat, ChatsUsers, ChatType
from untitled_python_project_1.chats.schemas import ChatOut
from untitled_python_project_1.config import GlobalSettings
from untitled_python_project_1.users.models import User


@pytest.mark.parametrize("mode", ["prod", "dev", "test"], ids=["prod", "dev", "test"])
@pytest.mark.asyncio(loop_scope="function")
async def test_get_all_chats_access_depends_on_mode(
    mode: Literal["prod", "dev", "test"],
    monkeypatch: pytest.MonkeyPatch,
    async_client_no_lifespan: AsyncClient,
    async_chat_factory: AsyncFactory[Chat],
) -> None:
    monkeypatch.setattr(GlobalSettings.get_global_settings(), "mode", mode)

    chats = await asyncio.gather(*async_chat_factory.create_batch(5))
    response = await async_client_no_lifespan.get("/chats/")

    if mode == "prod":
        assert response.status_code == status.HTTP_401_UNAUTHORIZED
        assert response.json()["detail"] == "Unauthorized access"
        return

    assert response.status_code == status.HTTP_200_OK

    expected = [ChatOut.model_validate(chat) for chat in chats]
    actual = [ChatOut.model_validate(chat) for chat in response.json()]

    assert sorted(actual, key=lambda chat: chat.cid) == sorted(expected, key=lambda chat: chat.cid)


@pytest.mark.asyncio(loop_scope="function")
async def test_get_my_chats(
    async_client_no_lifespan: AsyncClient,
    async_user_factory: AsyncFactory[User],
    async_chat_factory: AsyncFactory[Chat],
    async_chats_users_factory: AsyncFactory[ChatsUsers],
) -> None:
    user = await async_user_factory()
    other_user = await async_user_factory()
    user_chat = await async_chat_factory(type=ChatType.GROUP, name="User chat")
    other_chat = await async_chat_factory(type=ChatType.DIRECT, name=None)

    await async_chats_users_factory(chat=user_chat, user=user)
    await async_chats_users_factory(chat=other_chat, user=other_user)

    response = await async_client_no_lifespan.get("/chats/me", headers=_auth_headers(user.uid))

    assert response.status_code == status.HTTP_200_OK
    assert [ChatOut.model_validate(chat) for chat in response.json()] == [
        ChatOut.model_validate(user_chat)
    ]


@pytest.mark.asyncio(loop_scope="function")
async def test_get_my_chats_requires_authentication(
    async_client_no_lifespan: AsyncClient,
) -> None:
    response = await async_client_no_lifespan.get("/chats/me")
    assert response.status_code == status.HTTP_401_UNAUTHORIZED
    assert response.json()["detail"] == "Not authenticated"


@pytest.mark.parametrize("mode", ["prod", "dev", "test"], ids=["prod", "dev", "test"])
@pytest.mark.asyncio(loop_scope="function")
async def test_get_chat_access_depends_on_mode(
    mode: Literal["prod", "dev", "test"],
    monkeypatch: pytest.MonkeyPatch,
    async_client_no_lifespan: AsyncClient,
    async_chat_factory: AsyncFactory[Chat],
) -> None:
    monkeypatch.setattr(GlobalSettings.get_global_settings(), "mode", mode)

    chat = await async_chat_factory(type=ChatType.DIRECT, name=None)
    response = await async_client_no_lifespan.get(f"/chats/{chat.cid}")

    if mode == "prod":
        assert response.status_code == status.HTTP_401_UNAUTHORIZED
        assert response.json()["detail"] == "Unauthorized access"
        return

    assert response.status_code == status.HTTP_200_OK
    assert ChatOut.model_validate(response.json()) == ChatOut.model_validate(chat)


@pytest.mark.asyncio(loop_scope="function")
async def test_get_chat_not_found(
    monkeypatch: pytest.MonkeyPatch,
    async_client_no_lifespan: AsyncClient,
    faker: Faker,
) -> None:
    monkeypatch.setattr(GlobalSettings.get_global_settings(), "mode", "test")

    fake_cid = faker.uuid4(cast_to=None)
    response = await async_client_no_lifespan.get(f"/chats/{fake_cid}")

    assert response.status_code == status.HTTP_404_NOT_FOUND
    assert response.json()["detail"] == (
        f"Chat with cid {fake_cid} not found in the chat database."
    )


@pytest.mark.parametrize(
    ("chat_type", "name"),
    [(ChatType.DIRECT, None), (ChatType.GROUP, "Developers")],
    ids=["direct", "group"],
)
@pytest.mark.asyncio(loop_scope="function")
async def test_create_chat_success(
    chat_type: ChatType,
    name: str | None,
    async_client_no_lifespan: AsyncClient,
    async_user_factory: AsyncFactory[User],
) -> None:
    user = await async_user_factory()

    response = await async_client_no_lifespan.post(
        "/chats/",
        headers=_auth_headers(user.uid),
        json={"type": chat_type, "name": name},
    )

    assert response.status_code == status.HTTP_201_CREATED

    chat_out = ChatOut.model_validate(response.json())

    assert chat_out.type == chat_type
    assert chat_out.name == name


@pytest.mark.asyncio(loop_scope="function")
async def test_create_group_chat_requires_name(
    async_client_no_lifespan: AsyncClient,
    async_user_factory: AsyncFactory[User],
) -> None:
    user = await async_user_factory()

    response = await async_client_no_lifespan.post(
        "/chats/",
        headers=_auth_headers(user.uid),
        json={"type": ChatType.GROUP, "name": "   "},
    )

    assert response.status_code == status.HTTP_422_UNPROCESSABLE_CONTENT


@pytest.mark.asyncio(loop_scope="function")
async def test_create_chat_requires_authentication(
    async_client_no_lifespan: AsyncClient,
) -> None:
    response = await async_client_no_lifespan.post(
        "/chats/", json={"type": ChatType.DIRECT, "name": None}
    )
    assert response.status_code == status.HTTP_401_UNAUTHORIZED
    assert response.json()["detail"] == "Not authenticated"


@pytest.mark.asyncio(loop_scope="function")
async def test_update_group_chat_success(
    async_client_no_lifespan: AsyncClient,
    async_user_factory: AsyncFactory[User],
    async_chat_factory: AsyncFactory[Chat],
    async_chats_users_factory: AsyncFactory[ChatsUsers],
) -> None:
    user = await async_user_factory()
    chat = await async_chat_factory(type=ChatType.GROUP, name="Old name")
    await async_chats_users_factory(chat=chat, user=user)

    response = await async_client_no_lifespan.put(
        f"/chats/{chat.cid}",
        headers=_auth_headers(user.uid),
        json={"name": "New name"},
    )

    assert response.status_code == status.HTTP_200_OK
    assert ChatOut.model_validate(response.json()).name == "New name"


@pytest.mark.parametrize(
    "optional_name", ["Optional name", "", None], ids=["optional", "empty", "none"]
)
@pytest.mark.asyncio(loop_scope="function")
async def test_update_direct_chat_success(
    optional_name: str | None,
    async_client_no_lifespan: AsyncClient,
    async_user_factory: AsyncFactory[User],
    async_chat_factory: AsyncFactory[Chat],
    async_chats_users_factory: AsyncFactory[ChatsUsers],
) -> None:
    user = await async_user_factory()
    chat = await async_chat_factory(type=ChatType.DIRECT, name=None)
    await async_chats_users_factory(chat=chat, user=user)

    response = await async_client_no_lifespan.put(
        f"/chats/{chat.cid}",
        headers=_auth_headers(user.uid),
        json={"name": optional_name},
    )

    assert response.status_code == status.HTTP_200_OK
    assert ChatOut.model_validate(response.json()).name == optional_name


@pytest.mark.asyncio(loop_scope="function")
async def test_update_chat_not_found(
    async_client_no_lifespan: AsyncClient,
    async_user_factory: AsyncFactory[User],
    faker: Faker,
) -> None:
    user = await async_user_factory()
    fake_cid = faker.uuid4(cast_to=None)

    response = await async_client_no_lifespan.put(
        f"/chats/{fake_cid}",
        headers=_auth_headers(user.uid),
        json={"name": "New name"},
    )

    assert response.status_code == status.HTTP_404_NOT_FOUND
    assert response.json()["detail"] == (
        f"Chat with cid {fake_cid} not found in the chat database."
    )


@pytest.mark.asyncio(loop_scope="function")
async def test_update_chat_unauthorized(
    async_client_no_lifespan: AsyncClient,
    async_user_factory: AsyncFactory[User],
    async_chat_factory: AsyncFactory[Chat],
    async_chats_users_factory: AsyncFactory[ChatsUsers],
) -> None:
    owner = await async_user_factory()
    outsider = await async_user_factory()
    chat = await async_chat_factory(type=ChatType.GROUP, name="Group")
    await async_chats_users_factory(chat=chat, user=owner)

    response = await async_client_no_lifespan.put(
        f"/chats/{chat.cid}",
        headers=_auth_headers(outsider.uid),
        json={"name": "New name"},
    )

    assert response.status_code == status.HTTP_401_UNAUTHORIZED
    assert response.json()["detail"] == "Unauthorized access"


@pytest.mark.asyncio(loop_scope="function")
async def test_update_chat_requires_authentication(
    async_client_no_lifespan: AsyncClient,
    faker: Faker,
) -> None:
    fake_cid = faker.uuid4(cast_to=None)

    response = await async_client_no_lifespan.put(
        f"/chats/{fake_cid}",
        json={"name": "New name"},
    )

    assert response.status_code == status.HTTP_401_UNAUTHORIZED
    assert response.json()["detail"] == "Not authenticated"


@pytest.mark.parametrize("name", [None, "   "], ids=["none", "blank"])
@pytest.mark.asyncio(loop_scope="function")
async def test_update_group_chat_requires_nonempty_name(
    name: str | None,
    async_client_no_lifespan: AsyncClient,
    async_user_factory: AsyncFactory[User],
    async_chat_factory: AsyncFactory[Chat],
    async_chats_users_factory: AsyncFactory[ChatsUsers],
) -> None:
    user = await async_user_factory()
    chat = await async_chat_factory(type=ChatType.GROUP, name="Group")
    await async_chats_users_factory(chat=chat, user=user)

    response = await async_client_no_lifespan.put(
        f"/chats/{chat.cid}",
        headers=_auth_headers(user.uid),
        json={"name": name},
    )

    assert response.status_code == status.HTTP_422_UNPROCESSABLE_CONTENT
    assert response.json()["detail"] == "Group chats must have a non-empty name"


@pytest.mark.parametrize(
    "chat_type",
    [ChatType.DIRECT, ChatType.GROUP],
    ids=["direct", "group"],
)
@pytest.mark.asyncio(loop_scope="function")
async def test_delete_chat_success(
    chat_type: ChatType,
    async_client_no_lifespan: AsyncClient,
    async_user_factory: AsyncFactory[User],
    async_chat_factory: AsyncFactory[Chat],
    async_chats_users_factory: AsyncFactory[ChatsUsers],
) -> None:
    user = await async_user_factory()
    name = "Group" if chat_type == ChatType.GROUP else None
    chat = await async_chat_factory(type=chat_type, name=name)
    await async_chats_users_factory(chat=chat, user=user)

    response = await async_client_no_lifespan.delete(
        f"/chats/{chat.cid}", headers=_auth_headers(user.uid)
    )

    assert response.status_code == status.HTTP_200_OK
    assert ChatOut.model_validate(response.json()) == ChatOut.model_validate(chat)


@pytest.mark.asyncio(loop_scope="function")
async def test_delete_chat_not_found(
    async_client_no_lifespan: AsyncClient,
    async_user_factory: AsyncFactory[User],
    faker: Faker,
) -> None:
    user = await async_user_factory()
    fake_cid = faker.uuid4(cast_to=None)

    response = await async_client_no_lifespan.delete(
        f"/chats/{fake_cid}", headers=_auth_headers(user.uid)
    )

    assert response.status_code == status.HTTP_404_NOT_FOUND
    assert response.json()["detail"] == (
        f"Chat with cid {fake_cid} not found in the chat database."
    )


@pytest.mark.asyncio(loop_scope="function")
async def test_delete_chat_unauthorized(
    async_client_no_lifespan: AsyncClient,
    async_user_factory: AsyncFactory[User],
    async_chat_factory: AsyncFactory[Chat],
    async_chats_users_factory: AsyncFactory[ChatsUsers],
) -> None:
    owner = await async_user_factory()
    outsider = await async_user_factory()
    chat = await async_chat_factory(type=ChatType.DIRECT, name=None)
    await async_chats_users_factory(chat=chat, user=owner)

    response = await async_client_no_lifespan.delete(
        f"/chats/{chat.cid}", headers=_auth_headers(outsider.uid)
    )

    assert response.status_code == status.HTTP_401_UNAUTHORIZED
    assert response.json()["detail"] == "Unauthorized access"


@pytest.mark.asyncio(loop_scope="function")
async def test_delete_chat_requires_authentication(
    async_client_no_lifespan: AsyncClient,
    faker: Faker,
) -> None:
    fake_cid = faker.uuid4(cast_to=None)

    response = await async_client_no_lifespan.delete(f"/chats/{fake_cid}")

    assert response.status_code == status.HTTP_401_UNAUTHORIZED
    assert response.json()["detail"] == "Not authenticated"
