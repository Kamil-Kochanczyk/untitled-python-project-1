import asyncio
from typing import Literal

import pytest
from faker import Faker
from fastapi import status
from fbsa.types import AsyncFactory
from httpx import AsyncClient

from untitled_python_project_1.auth.schemas import AccessTokenOut, AccessTokenProvidedData
from untitled_python_project_1.auth.service import (
    create_access_token,
    verify_access_token,
)
from untitled_python_project_1.config import GlobalSettings
from untitled_python_project_1.users.models import User
from untitled_python_project_1.users.schemas import UserOut

VALID_PASSWORD = "Strong-password-123!"


@pytest.mark.parametrize("mode", ["prod", "dev", "test"], ids=["prod", "dev", "test"])
@pytest.mark.asyncio(loop_scope="function")
async def test_get_all_users_access_depends_on_mode(
    mode: Literal["prod", "dev", "test"],
    monkeypatch: pytest.MonkeyPatch,
    async_client_no_lifespan: AsyncClient,
    async_user_factory: AsyncFactory[User],
) -> None:
    monkeypatch.setattr(GlobalSettings.get_global_settings(), "mode", mode)

    if mode == "prod":
        response = await async_client_no_lifespan.get("/users/")
        assert response.status_code == status.HTTP_401_UNAUTHORIZED
        return

    users = await asyncio.gather(*async_user_factory.create_batch(3))
    response = await async_client_no_lifespan.get("/users/")

    assert response.status_code == status.HTTP_200_OK

    expected_users = [UserOut.model_validate(user) for user in users]
    response_users = [UserOut.model_validate(user) for user in response.json()]

    assert len(response_users) == len(expected_users)
    assert sorted(response_users, key=lambda user: user.uid) == sorted(
        expected_users, key=lambda user: user.uid
    )


@pytest.mark.asyncio(loop_scope="function")
async def test_get_current_user_successfully(
    async_client_no_lifespan: AsyncClient, async_user_factory: AsyncFactory[User]
) -> None:
    user = await async_user_factory()
    access_token = create_access_token(AccessTokenProvidedData(sub=user.uid))
    response = await async_client_no_lifespan.get(
        "/users/me", headers={"Authorization": f"Bearer {access_token}"}
    )
    assert response.status_code == status.HTTP_200_OK
    assert UserOut.model_validate(response.json()) == UserOut.model_validate(user)


@pytest.mark.asyncio(loop_scope="function")
async def test_get_current_user_not_found(
    async_client_no_lifespan: AsyncClient, faker: Faker
) -> None:
    fake_uid = faker.uuid4(cast_to=None)
    access_token = create_access_token(AccessTokenProvidedData(sub=fake_uid))
    response = await async_client_no_lifespan.get(
        "/users/me", headers={"Authorization": f"Bearer {access_token}"}
    )
    assert response.status_code == status.HTTP_404_NOT_FOUND
    assert response.json()["message"] == f"User with uid {fake_uid} not found in the user database."


@pytest.mark.asyncio(loop_scope="function")
async def test_get_current_user_not_active(
    async_client_no_lifespan: AsyncClient, async_user_factory: AsyncFactory[User]
) -> None:
    user = await async_user_factory(is_active=False)
    access_token = create_access_token(AccessTokenProvidedData(sub=user.uid))
    response = await async_client_no_lifespan.get(
        "/users/me", headers={"Authorization": f"Bearer {access_token}"}
    )
    assert response.status_code == status.HTTP_404_NOT_FOUND
    assert response.json()["message"] == f"User with uid {user.uid} is deactivated."


@pytest.mark.asyncio(loop_scope="function")
async def test_get_current_user_invalid_credentials(
    async_client_no_lifespan: AsyncClient,
) -> None:
    response = await async_client_no_lifespan.get(
        "/users/me",
        headers={"Authorization": "Bearer invalid-token"},
    )

    assert response.status_code == status.HTTP_401_UNAUTHORIZED
    assert response.json()["detail"] == "Invalid credentials in the token"


@pytest.mark.asyncio(loop_scope="function")
async def test_get_current_user_missing_credentials(
    async_client_no_lifespan: AsyncClient,
) -> None:
    response = await async_client_no_lifespan.get("/users/me")
    assert response.status_code == status.HTTP_401_UNAUTHORIZED


@pytest.mark.parametrize("mode", ["prod", "dev", "test"], ids=["prod", "dev", "test"])
@pytest.mark.asyncio(loop_scope="function")
async def test_get_user_access_depends_on_mode(
    mode: Literal["prod", "dev", "test"],
    monkeypatch: pytest.MonkeyPatch,
    async_client_no_lifespan: AsyncClient,
    async_user_factory: AsyncFactory[User],
) -> None:
    monkeypatch.setattr(GlobalSettings.get_global_settings(), "mode", mode)
    user = await async_user_factory()
    endpoint = f"/users/{user.uid}"

    if mode == "prod":
        response = await async_client_no_lifespan.get(endpoint)
        assert response.status_code == status.HTTP_401_UNAUTHORIZED
        return

    response = await async_client_no_lifespan.get(endpoint)

    assert response.status_code == status.HTTP_200_OK
    assert UserOut.model_validate(response.json()) == UserOut.model_validate(user)


@pytest.mark.asyncio(loop_scope="function")
async def test_get_user_not_found(
    monkeypatch: pytest.MonkeyPatch,
    async_client_no_lifespan: AsyncClient,
    faker: Faker,
) -> None:
    monkeypatch.setattr(GlobalSettings.get_global_settings(), "mode", "test")
    fake_uid = faker.uuid4(cast_to=None)

    response = await async_client_no_lifespan.get(f"/users/{fake_uid}")

    assert response.status_code == status.HTTP_404_NOT_FOUND
    assert response.json()["message"] == (
        f"User with uid {fake_uid} not found in the user database."
    )


@pytest.mark.asyncio(loop_scope="function")
async def test_create_user_username_taken(
    async_client_no_lifespan: AsyncClient,
    async_user_factory: AsyncFactory[User],
    faker: Faker,
) -> None:
    existing_user = await async_user_factory()

    response = await async_client_no_lifespan.post(
        "/users/",
        json={
            "username": existing_user.username,
            "email": faker.email(),
            "password": VALID_PASSWORD,
        },
    )

    assert response.status_code == status.HTTP_409_CONFLICT
    assert (
        response.json()["message"] == f"User with username {existing_user.username} already exists"
    )


@pytest.mark.asyncio(loop_scope="function")
async def test_create_user_email_taken(
    async_client_no_lifespan: AsyncClient,
    async_user_factory: AsyncFactory[User],
    faker: Faker,
) -> None:
    existing_user = await async_user_factory()

    response = await async_client_no_lifespan.post(
        "/users/",
        json={
            "username": faker.user_name(),
            "email": existing_user.email,
            "password": VALID_PASSWORD,
        },
    )

    assert response.status_code == status.HTTP_409_CONFLICT
    assert response.json()["message"] == f"User with email {existing_user.email} already exists"


@pytest.mark.asyncio(loop_scope="function")
async def test_create_user_success(
    async_client_no_lifespan: AsyncClient,
    faker: Faker,
) -> None:
    username = faker.user_name()
    email = faker.email()
    password = VALID_PASSWORD

    response = await async_client_no_lifespan.post(
        "/users/",
        json={"username": username, "email": email, "password": password},
    )

    assert response.status_code == status.HTTP_201_CREATED

    access_token_out = AccessTokenOut.model_validate(response.json())
    payload = verify_access_token(access_token_out.access_token)

    current_user_response = await async_client_no_lifespan.get(
        "/users/me",
        headers={"Authorization": f"Bearer {access_token_out.access_token}"},
    )

    assert current_user_response.status_code == status.HTTP_200_OK

    current_user = UserOut.model_validate(current_user_response.json())

    assert current_user.uid == payload.sub
    assert current_user.username == username
    assert current_user.email == email
    assert "session_refresh=" in response.headers["set-cookie"]


@pytest.mark.asyncio(loop_scope="function")
async def test_create_user_via_put_with_nonexistent_uid(
    async_client_no_lifespan: AsyncClient,
    faker: Faker,
) -> None:
    fake_uid = faker.uuid4(cast_to=None)
    username = faker.user_name()
    email = faker.email()
    password = VALID_PASSWORD

    response = await async_client_no_lifespan.put(
        f"/users/{fake_uid}",
        json={"username": username, "email": email, "password": password},
    )

    assert response.status_code == status.HTTP_201_CREATED

    access_token_out = AccessTokenOut.model_validate(response.json())
    payload = verify_access_token(access_token_out.access_token)

    current_user_response = await async_client_no_lifespan.get(
        "/users/me",
        headers={"Authorization": f"Bearer {access_token_out.access_token}"},
    )

    assert current_user_response.status_code == status.HTTP_200_OK

    current_user = UserOut.model_validate(current_user_response.json())

    assert current_user.uid == payload.sub
    assert current_user.username == username
    assert current_user.email == email
    assert "session_refresh=" in response.headers["set-cookie"]


@pytest.mark.asyncio(loop_scope="function")
async def test_put_user_success(
    async_client_no_lifespan: AsyncClient,
    async_user_factory: AsyncFactory[User],
    faker: Faker,
) -> None:
    original_password = "Original-password-123!"
    updated_password = "Updated-password-456!"
    user = await async_user_factory(password=original_password)
    access_token = create_access_token(AccessTokenProvidedData(sub=user.uid))
    username = faker.user_name()
    email = faker.email()

    response = await async_client_no_lifespan.put(
        f"/users/{user.uid}",
        headers={"Authorization": f"Bearer {access_token}"},
        json={
            "username": username,
            "email": email,
            "password": updated_password,
        },
    )

    assert response.status_code == status.HTTP_200_OK
    updated_user = UserOut.model_validate(response.json())
    assert str(updated_user.uid) == str(user.uid)
    assert updated_user.username == username
    assert updated_user.email == email

    old_password_response = await async_client_no_lifespan.post(
        "/auth/login",
        json={"username": username, "password": original_password},
    )
    new_password_response = await async_client_no_lifespan.post(
        "/auth/login",
        json={"username": username, "password": updated_password},
    )

    assert old_password_response.status_code == status.HTTP_401_UNAUTHORIZED
    assert new_password_response.status_code == status.HTTP_200_OK


@pytest.mark.parametrize(
    "current_user_case",
    ["missing_bearer", "not_found", "deactivated"],
    ids=["missing_bearer", "not-found", "deactivated"],
)
@pytest.mark.asyncio(loop_scope="function")
async def test_put_user_unauthorized_optional_current_user(
    current_user_case: Literal["missing_bearer", "not_found", "deactivated"],
    async_client_no_lifespan: AsyncClient,
    async_user_factory: AsyncFactory[User],
    faker: Faker,
) -> None:
    target_user = await async_user_factory()
    headers: dict[str, str] = {}

    if current_user_case == "not_found":
        access_token = create_access_token(AccessTokenProvidedData(sub=faker.uuid4(cast_to=None)))
        headers["Authorization"] = f"Bearer {access_token}"
    elif current_user_case == "deactivated":
        deactivated_user = await async_user_factory(is_active=False)
        access_token = create_access_token(AccessTokenProvidedData(sub=deactivated_user.uid))
        headers["Authorization"] = f"Bearer {access_token}"

    response = await async_client_no_lifespan.put(
        f"/users/{target_user.uid}",
        headers=headers,
        json={
            "username": faker.user_name(),
            "email": faker.email(),
            "password": VALID_PASSWORD,
        },
    )

    assert response.status_code == status.HTTP_401_UNAUTHORIZED
    assert response.json()["detail"] == "Unauthorized access"


@pytest.mark.asyncio(loop_scope="function")
async def test_put_user_wrong_uid(
    async_client_no_lifespan: AsyncClient,
    async_user_factory: AsyncFactory[User],
    faker: Faker,
) -> None:
    current_user = await async_user_factory()
    target_user = await async_user_factory()
    access_token = create_access_token(AccessTokenProvidedData(sub=current_user.uid))

    response = await async_client_no_lifespan.put(
        f"/users/{target_user.uid}",
        headers={"Authorization": f"Bearer {access_token}"},
        json={
            "username": faker.user_name(),
            "email": faker.email(),
            "password": VALID_PASSWORD,
        },
    )

    assert response.status_code == status.HTTP_401_UNAUTHORIZED
    assert response.json()["detail"] == "Unauthorized access"


@pytest.mark.asyncio(loop_scope="function")
async def test_put_user_invalid_credentials(
    async_client_no_lifespan: AsyncClient,
    faker: Faker,
) -> None:
    uid = faker.uuid4(cast_to=None)

    response = await async_client_no_lifespan.put(
        f"/users/{uid}",
        headers={"Authorization": "Bearer invalid-token"},
        json={
            "username": faker.user_name(),
            "email": faker.email(),
            "password": VALID_PASSWORD,
        },
    )

    assert response.status_code == status.HTTP_401_UNAUTHORIZED
    assert response.json()["detail"] == "Invalid credentials in the token"


@pytest.mark.asyncio(loop_scope="function")
async def test_patch_user_success(
    async_client_no_lifespan: AsyncClient,
    async_user_factory: AsyncFactory[User],
    faker: Faker,
) -> None:
    user = await async_user_factory()
    access_token = create_access_token(AccessTokenProvidedData(sub=user.uid))
    username = faker.user_name()
    email = faker.email()

    response = await async_client_no_lifespan.patch(
        f"/users/{user.uid}",
        headers={"Authorization": f"Bearer {access_token}"},
        json={"username": username, "email": email},
    )

    assert response.status_code == status.HTTP_200_OK

    patched_user = UserOut.model_validate(response.json())

    assert str(patched_user.uid) == str(user.uid)
    assert patched_user.username == username
    assert patched_user.email == email


@pytest.mark.asyncio(loop_scope="function")
async def test_patch_user_password(
    async_client_no_lifespan: AsyncClient,
    async_user_factory: AsyncFactory[User],
) -> None:
    original_password = "Original-password-123!"
    updated_password = "Updated-password-456!"
    user = await async_user_factory(password=original_password)
    access_token = create_access_token(AccessTokenProvidedData(sub=user.uid))

    response = await async_client_no_lifespan.patch(
        f"/users/{user.uid}",
        headers={"Authorization": f"Bearer {access_token}"},
        json={"password": updated_password},
    )

    assert response.status_code == status.HTTP_200_OK
    patched_user = UserOut.model_validate(response.json())
    assert patched_user.username == user.username
    assert patched_user.email == user.email

    old_password_response = await async_client_no_lifespan.post(
        "/auth/login",
        json={"username": user.username, "password": original_password},
    )
    new_password_response = await async_client_no_lifespan.post(
        "/auth/login",
        json={"username": user.username, "password": updated_password},
    )

    assert old_password_response.status_code == status.HTTP_401_UNAUTHORIZED
    assert new_password_response.status_code == status.HTTP_200_OK


@pytest.mark.asyncio(loop_scope="function")
async def test_patch_user_empty_data(
    async_client_no_lifespan: AsyncClient,
    async_user_factory: AsyncFactory[User],
) -> None:
    user = await async_user_factory()
    access_token = create_access_token(AccessTokenProvidedData(sub=user.uid))

    response = await async_client_no_lifespan.patch(
        f"/users/{user.uid}",
        headers={"Authorization": f"Bearer {access_token}"},
        json={},
    )

    assert response.status_code == status.HTTP_422_UNPROCESSABLE_CONTENT
    assert response.json()["detail"] == "No data provided"


@pytest.mark.asyncio(loop_scope="function")
async def test_patch_user_username_taken(
    async_client_no_lifespan: AsyncClient,
    async_user_factory: AsyncFactory[User],
) -> None:
    user = await async_user_factory()
    existing_user = await async_user_factory()
    access_token = create_access_token(AccessTokenProvidedData(sub=user.uid))

    response = await async_client_no_lifespan.patch(
        f"/users/{user.uid}",
        headers={"Authorization": f"Bearer {access_token}"},
        json={"username": existing_user.username},
    )

    assert response.status_code == status.HTTP_409_CONFLICT
    assert (
        response.json()["message"] == f"User with username {existing_user.username} already exists"
    )


@pytest.mark.asyncio(loop_scope="function")
async def test_patch_user_email_taken(
    async_client_no_lifespan: AsyncClient,
    async_user_factory: AsyncFactory[User],
) -> None:
    user = await async_user_factory()
    existing_user = await async_user_factory()
    access_token = create_access_token(AccessTokenProvidedData(sub=user.uid))

    response = await async_client_no_lifespan.patch(
        f"/users/{user.uid}",
        headers={"Authorization": f"Bearer {access_token}"},
        json={"email": existing_user.email},
    )

    assert response.status_code == status.HTTP_409_CONFLICT
    assert response.json()["message"] == f"User with email {existing_user.email} already exists"


@pytest.mark.asyncio(loop_scope="function")
async def test_patch_user_nonexistent_uid(
    async_client_no_lifespan: AsyncClient,
    async_user_factory: AsyncFactory[User],
    faker: Faker,
) -> None:
    current_user = await async_user_factory()
    fake_uid = faker.uuid4(cast_to=None)
    access_token = create_access_token(AccessTokenProvidedData(sub=current_user.uid))

    response = await async_client_no_lifespan.patch(
        f"/users/{fake_uid}",
        headers={"Authorization": f"Bearer {access_token}"},
        json={"username": faker.user_name()},
    )

    assert response.status_code == status.HTTP_404_NOT_FOUND
    assert response.json()["detail"] == (
        "Cannot update user with the given uid: such user doesn't exist"
    )


@pytest.mark.asyncio(loop_scope="function")
async def test_patch_user_unauthorized(
    async_client_no_lifespan: AsyncClient,
    async_user_factory: AsyncFactory[User],
    faker: Faker,
) -> None:
    current_user = await async_user_factory()
    target_user = await async_user_factory()
    access_token = create_access_token(AccessTokenProvidedData(sub=current_user.uid))

    response = await async_client_no_lifespan.patch(
        f"/users/{target_user.uid}",
        headers={"Authorization": f"Bearer {access_token}"},
        json={"username": faker.user_name()},
    )

    assert response.status_code == status.HTTP_401_UNAUTHORIZED
    assert response.json()["detail"] == "Unauthorized access"


@pytest.mark.asyncio(loop_scope="function")
async def test_patch_user_without_access_token(
    async_client_no_lifespan: AsyncClient,
    async_user_factory: AsyncFactory[User],
    faker: Faker,
) -> None:
    user = await async_user_factory()

    response = await async_client_no_lifespan.patch(
        f"/users/{user.uid}",
        json={"username": faker.user_name()},
    )

    assert response.status_code == status.HTTP_401_UNAUTHORIZED


@pytest.mark.asyncio(loop_scope="function")
async def test_delete_user_success(
    async_client_no_lifespan: AsyncClient,
    async_user_factory: AsyncFactory[User],
) -> None:
    user = await async_user_factory()
    access_token = create_access_token(AccessTokenProvidedData(sub=user.uid))

    response = await async_client_no_lifespan.delete(
        f"/users/{user.uid}",
        headers={"Authorization": f"Bearer {access_token}"},
    )

    assert response.status_code == status.HTTP_200_OK
    deleted_user = UserOut.model_validate(response.json())
    assert deleted_user == UserOut.model_validate(user)
    get_deleted_user_response = await async_client_no_lifespan.get(f"/users/{user.uid}")
    assert get_deleted_user_response.status_code == status.HTTP_404_NOT_FOUND


@pytest.mark.asyncio(loop_scope="function")
async def test_delete_user_nonexistent_uid(
    async_client_no_lifespan: AsyncClient,
    async_user_factory: AsyncFactory[User],
    faker: Faker,
) -> None:
    current_user = await async_user_factory()
    fake_uid = faker.uuid4(cast_to=None)
    access_token = create_access_token(AccessTokenProvidedData(sub=current_user.uid))

    response = await async_client_no_lifespan.delete(
        f"/users/{fake_uid}",
        headers={"Authorization": f"Bearer {access_token}"},
    )

    assert response.status_code == status.HTTP_404_NOT_FOUND
    assert response.json()["detail"] == (
        "Cannot delete user with the given uid: such user doesn't exist"
    )


@pytest.mark.asyncio(loop_scope="function")
async def test_delete_user_unauthorized(
    async_client_no_lifespan: AsyncClient,
    async_user_factory: AsyncFactory[User],
) -> None:
    current_user = await async_user_factory()
    target_user = await async_user_factory()
    access_token = create_access_token(AccessTokenProvidedData(sub=current_user.uid))

    response = await async_client_no_lifespan.delete(
        f"/users/{target_user.uid}",
        headers={"Authorization": f"Bearer {access_token}"},
    )

    assert response.status_code == status.HTTP_401_UNAUTHORIZED
    assert response.json()["detail"] == "Unauthorized access"


@pytest.mark.asyncio(loop_scope="function")
async def test_delete_user_without_access_token(
    async_client_no_lifespan: AsyncClient,
    async_user_factory: AsyncFactory[User],
) -> None:
    user = await async_user_factory()

    response = await async_client_no_lifespan.delete(f"/users/{user.uid}")

    assert response.status_code == status.HTTP_401_UNAUTHORIZED
