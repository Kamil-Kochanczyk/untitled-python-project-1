import pytest
from fastapi.testclient import TestClient
from httpx import AsyncClient


def test_sync_root_simple(client_no_lifespan: TestClient) -> None:
    response = client_no_lifespan.get("/")
    assert response.status_code == 200
    assert response.json() == {"Bello": "Papaya"}


def test_sync_root_full(client_lifespan: TestClient) -> None:
    response = client_lifespan.get("/")
    assert response.status_code == 200
    assert response.json() == {"Bello": "Papaya"}


@pytest.mark.asyncio(loop_scope="function")
async def test_async_root_simple(async_client_no_lifespan: AsyncClient) -> None:
    response = await async_client_no_lifespan.get("/")
    assert response.status_code == 200
    assert response.json() == {"Bello": "Papaya"}


@pytest.mark.asyncio(loop_scope="function")
async def test_async_root_full(async_client_lifespan: AsyncClient) -> None:
    response = await async_client_lifespan.get("/")
    assert response.status_code == 200
    assert response.json() == {"Bello": "Papaya"}
