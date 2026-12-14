import datetime as dt

import pytest
from faker import Faker
from fastapi import status
from fbsa.types import AsyncFactory
from httpx import AsyncClient
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from untitled_python_project_1.auth import constants as ac
from untitled_python_project_1.auth.config import AuthSettings
from untitled_python_project_1.auth.models import RefreshToken, SessionFamily
from untitled_python_project_1.auth.schemas import AccessTokenOut, AccessTokenProvidedData
from untitled_python_project_1.auth.service import create_access_token, verify_access_token
from untitled_python_project_1.auth.utils import hash_token
from untitled_python_project_1.users.models import User


def _set_refresh_cookie(client: AsyncClient, refresh_token: str) -> None:
    client.cookies.clear()
    client.cookies.set(ac.RT_COOKIE_KEY, refresh_token, path="/auth")


@pytest.mark.parametrize("identifier", ["username", "email"], ids=["username", "email"])
@pytest.mark.asyncio(loop_scope="function")
async def test_login_successful(
    identifier: str,
    async_client_no_lifespan: AsyncClient,
    async_user_factory: AsyncFactory[User],
) -> None:
    password = "Correct-password-123!"
    user = await async_user_factory(password=password)

    response = await async_client_no_lifespan.post(
        "/auth/login",
        json={identifier: getattr(user, identifier), "password": password},
    )

    assert response.status_code == status.HTTP_200_OK

    access_token_out = AccessTokenOut.model_validate(response.json())
    access_token_payload = verify_access_token(access_token_out.access_token)

    assert str(access_token_payload.sub) == str(user.uid)
    assert "session_refresh=" in response.headers["set-cookie"]


@pytest.mark.parametrize("identifier", ["username", "email"], ids=["username", "email"])
@pytest.mark.asyncio(loop_scope="function")
async def test_login_invalid_identifier(
    identifier: str,
    async_client_no_lifespan: AsyncClient,
    async_user_factory: AsyncFactory[User],
    faker: Faker,
) -> None:
    pswd = "Correct-password-123!"
    _ = await async_user_factory(password=pswd)

    invalid_identifier = faker.user_name() if identifier == "username" else faker.email()

    response = await async_client_no_lifespan.post(
        "/auth/login",
        json={identifier: invalid_identifier, "password": pswd},
    )

    assert response.status_code == status.HTTP_401_UNAUTHORIZED
    assert response.json()["detail"] == "Invalid username/email or password"


@pytest.mark.asyncio(loop_scope="function")
async def test_login_invalid_password(
    async_client_no_lifespan: AsyncClient,
    async_user_factory: AsyncFactory[User],
) -> None:
    user = await async_user_factory(password="Correct-password-123!")

    response = await async_client_no_lifespan.post(
        "/auth/login",
        json={"username": user.username, "password": "Incorrect-password-456!"},
    )

    assert response.status_code == status.HTTP_401_UNAUTHORIZED
    assert response.json()["detail"] == "Invalid username/email or password"


@pytest.mark.asyncio(loop_scope="function")
async def test_login_deactivated_user(
    async_client_no_lifespan: AsyncClient,
    async_user_factory: AsyncFactory[User],
) -> None:
    pswd = "Correct-password-123!"
    user = await async_user_factory(is_active=False, password=pswd)

    response = await async_client_no_lifespan.post(
        "/auth/login",
        json={"username": user.username, "password": pswd},
    )

    assert response.status_code == status.HTTP_404_NOT_FOUND
    assert response.json()["message"] == f"User with uid {user.uid} is deactivated."


@pytest.mark.parametrize(
    "login_data",
    [
        {"password": "Valid-password-123!"},
        {"email": "not-an-email", "password": "Valid-password-123!"},
    ],
    ids=["missing-identifier", "malformed-email"],
)
@pytest.mark.asyncio(loop_scope="function")
async def test_login_invalid_form_data(
    login_data: dict[str, str],
    async_client_no_lifespan: AsyncClient,
) -> None:
    response = await async_client_no_lifespan.post("/auth/login", json=login_data)
    assert response.status_code == status.HTTP_422_UNPROCESSABLE_CONTENT


@pytest.mark.asyncio(loop_scope="function")
async def test_refresh_successful(
    async_client_no_lifespan: AsyncClient,
    async_user_factory: AsyncFactory[User],
) -> None:
    password = "Correct-password-123!"
    user = await async_user_factory(password=password)
    login_response = await async_client_no_lifespan.post(
        "/auth/login", json={"username": user.username, "password": password}
    )
    assert login_response.status_code == status.HTTP_200_OK
    refresh_token = login_response.cookies.get(ac.RT_COOKIE_KEY)
    assert refresh_token is not None

    _set_refresh_cookie(async_client_no_lifespan, refresh_token)
    response = await async_client_no_lifespan.post("/auth/refresh")

    assert response.status_code == status.HTTP_200_OK
    access_token_out = AccessTokenOut.model_validate(response.json())
    access_token_payload = verify_access_token(access_token_out.access_token)
    assert str(access_token_payload.sub) == str(user.uid)

    rotated_refresh_token = response.cookies.get(ac.RT_COOKIE_KEY)
    assert rotated_refresh_token is not None
    assert rotated_refresh_token != refresh_token


@pytest.mark.asyncio(loop_scope="function")
async def test_refresh_missing_token(
    async_client_no_lifespan: AsyncClient,
) -> None:
    response = await async_client_no_lifespan.post("/auth/refresh")
    assert response.status_code == status.HTTP_401_UNAUTHORIZED
    assert response.json()["detail"] == "Unauthorized access"


@pytest.mark.asyncio(loop_scope="function")
async def test_refresh_invalid_token(
    async_client_no_lifespan: AsyncClient,
) -> None:
    _set_refresh_cookie(async_client_no_lifespan, "invalid-refresh-token")
    response = await async_client_no_lifespan.post("/auth/refresh")
    assert response.status_code == status.HTTP_401_UNAUTHORIZED
    assert response.json()["detail"] == "Invalid credentials in the token"


@pytest.mark.asyncio(loop_scope="function")
async def test_refresh_expired_token(
    async_client_no_lifespan: AsyncClient,
    async_session: AsyncSession,
    async_user_factory: AsyncFactory[User],
) -> None:
    password = "Correct-password-123!"
    user = await async_user_factory(password=password)
    login_response = await async_client_no_lifespan.post(
        "/auth/login", json={"username": user.username, "password": password}
    )
    refresh_token = login_response.cookies.get(ac.RT_COOKIE_KEY)
    assert refresh_token is not None

    result = await async_session.execute(
        select(RefreshToken).where(RefreshToken.hashed_rt == hash_token(refresh_token))
    )
    db_refresh_token = result.scalar_one()
    db_refresh_token.expires_at = dt.datetime.now(tz=dt.UTC) - dt.timedelta(seconds=1)
    await async_session.commit()

    _set_refresh_cookie(async_client_no_lifespan, refresh_token)
    response = await async_client_no_lifespan.post("/auth/refresh")

    assert response.status_code == status.HTTP_401_UNAUTHORIZED
    assert response.json()["detail"] == "Unauthorized access"


@pytest.mark.asyncio(loop_scope="function")
async def test_refresh_revoked_session(
    async_client_no_lifespan: AsyncClient,
    async_session: AsyncSession,
    async_user_factory: AsyncFactory[User],
) -> None:
    password = "Correct-password-123!"
    user = await async_user_factory(password=password)
    login_response = await async_client_no_lifespan.post(
        "/auth/login", json={"username": user.username, "password": password}
    )
    refresh_token = login_response.cookies.get(ac.RT_COOKIE_KEY)
    assert refresh_token is not None

    result = await async_session.execute(select(SessionFamily).where(SessionFamily.uid == user.uid))
    session_family = result.scalar_one()
    session_family.is_revoked = True
    await async_session.commit()

    _set_refresh_cookie(async_client_no_lifespan, refresh_token)
    response = await async_client_no_lifespan.post("/auth/refresh")

    assert response.status_code == status.HTTP_401_UNAUTHORIZED
    assert response.json()["detail"] == "Unauthorized access"


@pytest.mark.asyncio(loop_scope="function")
async def test_refresh_deactivated_user_revokes_sessions(
    async_client_no_lifespan: AsyncClient,
    async_session: AsyncSession,
    async_user_factory: AsyncFactory[User],
) -> None:
    password = "Correct-password-123!"
    user = await async_user_factory(password=password)
    first_login_response = await async_client_no_lifespan.post(
        "/auth/login", json={"username": user.username, "password": password}
    )
    second_login_response = await async_client_no_lifespan.post(
        "/auth/login", json={"username": user.username, "password": password}
    )
    first_refresh_token = first_login_response.cookies.get(ac.RT_COOKIE_KEY)
    second_refresh_token = second_login_response.cookies.get(ac.RT_COOKIE_KEY)
    assert first_refresh_token is not None
    assert second_refresh_token is not None

    user.is_active = False
    await async_session.commit()

    _set_refresh_cookie(async_client_no_lifespan, first_refresh_token)
    response = await async_client_no_lifespan.post("/auth/refresh")

    assert response.status_code == status.HTTP_401_UNAUTHORIZED
    assert response.json()["detail"] == "Unauthorized access"

    user.is_active = True
    await async_session.commit()

    _set_refresh_cookie(async_client_no_lifespan, second_refresh_token)
    second_response = await async_client_no_lifespan.post("/auth/refresh")

    assert second_response.status_code == status.HTTP_401_UNAUTHORIZED
    assert second_response.json()["detail"] == "Unauthorized access"


@pytest.mark.asyncio(loop_scope="function")
async def test_refresh_token_reuse_tolerated(
    async_client_no_lifespan: AsyncClient,
    async_user_factory: AsyncFactory[User],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(AuthSettings.get_auth_settings(), "refresh_token_grace_sec", 120)

    password = "Correct-password-123!"
    user = await async_user_factory(password=password)
    login_response = await async_client_no_lifespan.post(
        "/auth/login", json={"username": user.username, "password": password}
    )
    refresh_token = login_response.cookies.get(ac.RT_COOKIE_KEY)
    assert refresh_token is not None

    _set_refresh_cookie(async_client_no_lifespan, refresh_token)
    first_response = await async_client_no_lifespan.post("/auth/refresh")
    _set_refresh_cookie(async_client_no_lifespan, refresh_token)
    second_response = await async_client_no_lifespan.post("/auth/refresh")

    assert first_response.status_code == status.HTTP_200_OK
    assert second_response.status_code == status.HTTP_200_OK

    first_access_token = AccessTokenOut.model_validate(first_response.json()).access_token
    second_access_token = AccessTokenOut.model_validate(second_response.json()).access_token
    first_payload = verify_access_token(first_access_token)
    second_payload = verify_access_token(second_access_token)

    assert str(first_payload.sub) == str(user.uid)
    assert str(second_payload.sub) == str(user.uid)
    assert first_access_token != second_access_token

    first_successor = first_response.cookies.get(ac.RT_COOKIE_KEY)
    second_successor = second_response.cookies.get(ac.RT_COOKIE_KEY)

    assert first_successor is not None
    assert second_successor == first_successor
    assert first_successor != refresh_token


@pytest.mark.asyncio(loop_scope="function")
async def test_refresh_reuse_within_grace_without_successor_raises(
    async_client_no_lifespan: AsyncClient,
    async_session: AsyncSession,
    async_user_factory: AsyncFactory[User],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(AuthSettings.get_auth_settings(), "refresh_token_grace_sec", 120)

    password = "Correct-password-123!"
    user = await async_user_factory(password=password)
    login_response = await async_client_no_lifespan.post(
        "/auth/login", json={"username": user.username, "password": password}
    )
    refresh_token = login_response.cookies.get(ac.RT_COOKIE_KEY)
    assert refresh_token is not None

    result = await async_session.execute(
        select(RefreshToken).where(RefreshToken.hashed_rt == hash_token(refresh_token))
    )
    db_refresh_token = result.scalar_one()
    db_refresh_token.used_at = dt.datetime.now(tz=dt.UTC)
    await async_session.commit()

    _set_refresh_cookie(async_client_no_lifespan, refresh_token)

    with pytest.raises(
        RuntimeError,
        match="Reused refresh token has no successor assigned within valid grace period",
    ):
        await async_client_no_lifespan.post("/auth/refresh")


@pytest.mark.asyncio(loop_scope="function")
async def test_refresh_token_reuse_not_tolerated(
    async_client_no_lifespan: AsyncClient,
    async_session: AsyncSession,
    async_user_factory: AsyncFactory[User],
) -> None:
    password = "Correct-password-123!"
    user = await async_user_factory(password=password)
    first_login_response = await async_client_no_lifespan.post(
        "/auth/login", json={"username": user.username, "password": password}
    )
    second_login_response = await async_client_no_lifespan.post(
        "/auth/login", json={"username": user.username, "password": password}
    )
    first_refresh_token = first_login_response.cookies.get(ac.RT_COOKIE_KEY)
    second_refresh_token = second_login_response.cookies.get(ac.RT_COOKIE_KEY)

    assert first_refresh_token is not None
    assert second_refresh_token is not None

    result = await async_session.execute(
        select(RefreshToken).where(RefreshToken.hashed_rt == hash_token(first_refresh_token))
    )
    db_refresh_token = result.scalar_one()
    db_refresh_token.used_at = dt.datetime.now(tz=dt.UTC) - dt.timedelta(
        days=1
    )  # outside grace period
    await async_session.commit()

    _set_refresh_cookie(async_client_no_lifespan, first_refresh_token)
    response = await async_client_no_lifespan.post("/auth/refresh")

    assert response.status_code == status.HTTP_401_UNAUTHORIZED
    assert response.json()["detail"] == "Refresh token reuse detected"

    _set_refresh_cookie(async_client_no_lifespan, second_refresh_token)
    second_response = await async_client_no_lifespan.post("/auth/refresh")

    # session should be revoked now
    assert second_response.status_code == status.HTTP_401_UNAUTHORIZED
    assert second_response.json()["detail"] == "Unauthorized access"


@pytest.mark.asyncio(loop_scope="function")
async def test_logout_without_token(
    async_client_no_lifespan: AsyncClient,
) -> None:
    response = await async_client_no_lifespan.post("/auth/logout")
    assert response.status_code == status.HTTP_204_NO_CONTENT
    set_cookie = response.headers["set-cookie"]
    assert f"{ac.RT_COOKIE_KEY}=" in set_cookie
    assert "max-age=0" in set_cookie.lower()


@pytest.mark.asyncio(loop_scope="function")
async def test_logout_invalid_token(
    async_client_no_lifespan: AsyncClient,
) -> None:
    _set_refresh_cookie(async_client_no_lifespan, "invalid-refresh-token")
    response = await async_client_no_lifespan.post("/auth/logout")
    assert response.status_code == status.HTTP_204_NO_CONTENT
    set_cookie = response.headers["set-cookie"]
    assert f"{ac.RT_COOKIE_KEY}=" in set_cookie
    assert "max-age=0" in set_cookie.lower()


@pytest.mark.asyncio(loop_scope="function")
async def test_logout_revokes_session(
    async_client_no_lifespan: AsyncClient,
    async_user_factory: AsyncFactory[User],
) -> None:
    password = "Correct-password-123!"
    user = await async_user_factory(password=password)
    login_response = await async_client_no_lifespan.post(
        "/auth/login", json={"username": user.username, "password": password}
    )
    refresh_token = login_response.cookies.get(ac.RT_COOKIE_KEY)
    assert refresh_token is not None

    _set_refresh_cookie(async_client_no_lifespan, refresh_token)
    response = await async_client_no_lifespan.post("/auth/logout")

    assert response.status_code == status.HTTP_204_NO_CONTENT
    set_cookie = response.headers["set-cookie"]
    assert f"{ac.RT_COOKIE_KEY}=" in set_cookie
    assert "max-age=0" in set_cookie.lower()

    _set_refresh_cookie(async_client_no_lifespan, refresh_token)
    refresh_response = await async_client_no_lifespan.post("/auth/refresh")

    assert refresh_response.status_code == status.HTTP_401_UNAUTHORIZED
    assert refresh_response.json()["detail"] == "Unauthorized access"


@pytest.mark.asyncio(loop_scope="function")
async def test_get_websocket_token_success(
    async_client_no_lifespan: AsyncClient,
    async_user_factory: AsyncFactory[User],
) -> None:
    user = await async_user_factory()
    access_token = create_access_token(AccessTokenProvidedData(sub=user.uid))

    response = await async_client_no_lifespan.get(
        "/auth/ws-token",
        headers={"Authorization": f"Bearer {access_token}"},
    )

    assert response.status_code == status.HTTP_200_OK
    assert response.headers["cache-control"] == "no-store"

    ws_token = AccessTokenOut.model_validate(response.json()).access_token
    payload = verify_access_token(ws_token, expected_type="ws-access")

    assert str(payload.sub) == str(user.uid)


@pytest.mark.asyncio(loop_scope="function")
async def test_get_websocket_token_missing_credentials(
    async_client_no_lifespan: AsyncClient,
) -> None:
    response = await async_client_no_lifespan.get("/auth/ws-token")
    assert response.status_code == status.HTTP_401_UNAUTHORIZED


@pytest.mark.asyncio(loop_scope="function")
async def test_get_websocket_token_invalid_credentials(
    async_client_no_lifespan: AsyncClient,
) -> None:
    response = await async_client_no_lifespan.get(
        "/auth/ws-token",
        headers={"Authorization": "Bearer invalid-token"},
    )
    assert response.status_code == status.HTTP_401_UNAUTHORIZED
    assert response.json()["detail"] == "Invalid credentials in the token"


@pytest.mark.asyncio(loop_scope="function")
async def test_get_websocket_token_rejects_websocket_access_token(
    async_client_no_lifespan: AsyncClient,
    async_user_factory: AsyncFactory[User],
) -> None:
    user = await async_user_factory()
    websocket_access_token = create_access_token(
        AccessTokenProvidedData(sub=user.uid), for_websockets=True
    )

    response = await async_client_no_lifespan.get(
        "/auth/ws-token",
        headers={"Authorization": f"Bearer {websocket_access_token}"},
    )

    assert response.status_code == status.HTTP_401_UNAUTHORIZED
    assert response.json()["detail"] == "Invalid credentials in the token"


@pytest.mark.asyncio(loop_scope="function")
async def test_get_websocket_token_user_not_found(
    async_client_no_lifespan: AsyncClient,
    faker: Faker,
) -> None:
    fake_uid = faker.uuid4(cast_to=None)
    access_token = create_access_token(AccessTokenProvidedData(sub=fake_uid))

    response = await async_client_no_lifespan.get(
        "/auth/ws-token",
        headers={"Authorization": f"Bearer {access_token}"},
    )

    assert response.status_code == status.HTTP_404_NOT_FOUND
    assert response.json()["message"] == (
        f"User with uid {fake_uid} not found in the user database."
    )


@pytest.mark.asyncio(loop_scope="function")
async def test_get_websocket_token_deactivated_user(
    async_client_no_lifespan: AsyncClient,
    async_user_factory: AsyncFactory[User],
) -> None:
    user = await async_user_factory(is_active=False)
    access_token = create_access_token(AccessTokenProvidedData(sub=user.uid))

    response = await async_client_no_lifespan.get(
        "/auth/ws-token",
        headers={"Authorization": f"Bearer {access_token}"},
    )

    assert response.status_code == status.HTTP_404_NOT_FOUND
    assert response.json()["message"] == f"User with uid {user.uid} is deactivated."
