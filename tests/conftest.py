import uuid
from collections.abc import AsyncGenerator, Generator
from contextlib import asynccontextmanager
from pathlib import Path

import pytest
import pytest_asyncio
from alembic.config import Config
from asgi_lifespan import LifespanManager
from fastapi import FastAPI
from fastapi.testclient import TestClient
from fbsa.types import AsyncFactory, AsyncFactoryMaker
from httpx import ASGITransport, AsyncClient
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine
from sqlalchemy.pool import NullPool

from alembic import command
from untitled_python_project_1.auth.models import RefreshToken, SessionFamily
from untitled_python_project_1.auth.schemas import AccessTokenProvidedData
from untitled_python_project_1.auth.service import create_access_token
from untitled_python_project_1.chats.models import Chat, ChatsUsers, Message
from untitled_python_project_1.config import GlobalSettings
from untitled_python_project_1.dependencies import get_async_session, get_async_session_maker
from untitled_python_project_1.main import app
from untitled_python_project_1.users.models import User

from .factories import (
    ChatFactory,
    ChatsUsersFactory,
    MessageFactory,
    RefreshTokenFactory,
    SessionFamilyFactory,
    UserFactory,
)

# enable plugin for async factory boy
pytest_plugins = "fbsa.pytest"


# we assume that the correct env vars are already injected into pytest's runtime env (e.g. via env_file in docker compose)
alembic_config = Config(
    Path.cwd().resolve() / "alembic.ini",
    toml_file=Path.cwd().resolve() / "pyproject.toml",
)


# NullPool provides event loop safety
# instead of keeping open connections in memory for future requests,
# it opens a brand-new database connection every time an app needs one
# and immediately closes it when the task is done
aengine = create_async_engine(
    GlobalSettings.get_global_settings().get_db_url_psycopg_async_dialect,
    echo=False,
    poolclass=NullPool,
)


# explicit seed for faker
@pytest.fixture(scope="session", autouse=True)
def faker_seed() -> int:
    return 424242


# provide helper fixtures for async factory boy factories


@pytest.fixture
def async_user_factory(
    sqlalchemy_async_factory: AsyncFactoryMaker[User],
) -> AsyncFactory[User]:
    return sqlalchemy_async_factory(UserFactory)


@pytest.fixture
def async_session_family_factory(
    sqlalchemy_async_factory: AsyncFactoryMaker[SessionFamily],
) -> AsyncFactory[SessionFamily]:
    return sqlalchemy_async_factory(SessionFamilyFactory)


@pytest.fixture
def async_refresh_token_factory(
    sqlalchemy_async_factory: AsyncFactoryMaker[RefreshToken],
) -> AsyncFactory[RefreshToken]:
    return sqlalchemy_async_factory(RefreshTokenFactory)


@pytest.fixture
def async_chat_factory(sqlalchemy_async_factory: AsyncFactoryMaker[Chat]) -> AsyncFactory[Chat]:
    return sqlalchemy_async_factory(ChatFactory)


@pytest.fixture
def async_chats_users_factory(
    sqlalchemy_async_factory: AsyncFactoryMaker[ChatsUsers],
) -> AsyncFactory[ChatsUsers]:
    return sqlalchemy_async_factory(ChatsUsersFactory)


@pytest.fixture
def async_message_factory(
    sqlalchemy_async_factory: AsyncFactoryMaker[Message],
) -> AsyncFactory[Message]:
    return sqlalchemy_async_factory(MessageFactory)


# xdist's controller configures before starting workers
# only the controller may migrate
# workerinput is a dict attached to config by pytest-xdist
# it only exists inside spawned worker nodes
# it is absent on the main controller process and during standard single-process runs


def pytest_configure(config: pytest.Config) -> None:
    if hasattr(config, "workerinput"):
        return

    settings = GlobalSettings.get_global_settings()
    if settings.mode != "test" or settings.db_name != "app_test":
        raise RuntimeError(
            "Refusing to run tests unless MODE=test and DB_NAME=app_test; "
            f"got MODE={settings.mode!r}, DB_NAME={settings.db_name!r}"
        )

    alembic_url = settings.get_db_url_psycopg_async_dialect
    alembic_config.set_main_option("sqlalchemy.url", alembic_url)

    command.downgrade(alembic_config, "base")
    command.upgrade(alembic_config, "head")


# pytest runs sync tests sequentially in the main thread
# to run async tests, a plugin is needed
# this plugin spins up an event loop for running async test in the main thread
# and discards this event loop after the test is done
# conceptually: sync -> sync -> asyncio.run(async) -> sync -> sync -> asyncio.run(async) -> ...
# therefore, async tests also run sequentially
# to be more precise: separate event loops are created for different scopes (e.g. "function", "session"), analogically to fixtures
# each event loop should live at least as long as fixtures that use it (each fixture should be assigned to appropriate event loop)
# default even loop scope is "function"
# moreover, all async code within a test should share the same event loop


# tests must be isolated but in the app commit() is called pretty often
# to be able to rollback changes and never commit anything during tests, we change the behavior of sessions
# we bind sessions to an existing outer connection which starts an outer transaction (BEGIN TRANSACTION)
# this outer transaction performs rollback at the end of the test to discard all changes made during a test (ROLLBACK)
# rollback is possible because each created session is bound to the outer transaction with join_transaction_mode="create_savepoint"
# sessions can see that there already exists an outer transaction and so they join it by creating a savepoint (SAVEPOINT)
# the behavior of commit() is also changed
# instead of doing COMMIT, commit() releases (deletes) the created savepoint (RELEASE SAVEPOINT)
# rollback() also doesn't rollback the entire outer transaction, it only rollbacks to the created savepoint (ROLLBACK TO)


@pytest_asyncio.fixture(scope="function", loop_scope="function")
async def async_session_maker() -> AsyncGenerator[async_sessionmaker[AsyncSession]]:
    async with aengine.connect() as aconn:
        outer_transaction = await aconn.begin()
        asession_maker = async_sessionmaker(
            bind=aconn, join_transaction_mode="create_savepoint", expire_on_commit=False
        )
        try:
            yield asession_maker
        finally:
            await outer_transaction.rollback()


@pytest_asyncio.fixture(scope="function", loop_scope="function")
async def async_session(
    async_session_maker: async_sessionmaker[AsyncSession],
) -> AsyncGenerator[AsyncSession]:
    async with async_session_maker() as asession:
        yield asession


@pytest_asyncio.fixture(scope="function", loop_scope="function")
async def async_app_deps_overridden(
    async_session_maker: async_sessionmaker[AsyncSession],
    async_session: AsyncSession,
) -> AsyncGenerator[FastAPI]:
    original = app.dependency_overrides.copy()

    async def _override_async_session_maker() -> async_sessionmaker[AsyncSession]:
        return async_session_maker

    async def _override_async_session() -> AsyncGenerator[AsyncSession]:
        yield async_session

    app.dependency_overrides[get_async_session_maker] = _override_async_session_maker
    app.dependency_overrides[get_async_session] = _override_async_session

    yield app

    app.dependency_overrides = original


# AsyncTransport:
# - sends requests in-memory to ASGI (scope + receive + send) apps instead of over network sockets
# AsyncClient:
# - doesn't create any background threads, uses the pytest's event loops
# - gives nice interface to an ASGI app allowing to send requests and receive responses easily
# - doesn't invoke lifespan protocol of the app
# LifespanManager:
# - invokes ASGI lifespan protocol


@pytest_asyncio.fixture(scope="function", loop_scope="function")
async def async_client_no_lifespan(
    async_app_deps_overridden: FastAPI,
) -> AsyncGenerator[AsyncClient]:
    transport = ASGITransport(app=async_app_deps_overridden)
    async with AsyncClient(transport=transport, base_url="http://dummy") as ac:
        yield ac


@pytest_asyncio.fixture(scope="function", loop_scope="function")
async def async_client_lifespan(
    async_app_deps_overridden: FastAPI,
) -> AsyncGenerator[AsyncClient]:
    async with LifespanManager(app=async_app_deps_overridden) as lm:
        transport = ASGITransport(app=lm.app)
        async with AsyncClient(transport=transport, base_url="http://dummy") as ac:
            yield ac


# sync fixtures cannot request async fixtures
# moreover, TestClient creates its own background thread with an event loop
# so the async dependencies need to be somehow defined such that they don't use pytest's event loop but that of TestClient
# this is achieved be defining dependencies as inner functions


@pytest.fixture
def app_deps_overridden() -> Generator[FastAPI]:
    original = app.dependency_overrides.copy()

    @asynccontextmanager
    async def _transactional_asession_maker() -> AsyncGenerator[async_sessionmaker[AsyncSession]]:
        async with aengine.connect() as aconn:
            outer_transaction = await aconn.begin()
            asession_maker = async_sessionmaker(
                bind=aconn, join_transaction_mode="create_savepoint", expire_on_commit=False
            )
            try:
                yield asession_maker
            finally:
                await outer_transaction.rollback()

    async def _override_async_session_maker() -> AsyncGenerator[async_sessionmaker[AsyncSession]]:
        async with _transactional_asession_maker() as asession_maker:
            yield asession_maker

    async def _override_async_session() -> AsyncGenerator[AsyncSession]:
        async with (
            _transactional_asession_maker() as asession_maker,
            asession_maker() as asession,
        ):
            yield asession

    app.dependency_overrides[get_async_session_maker] = _override_async_session_maker
    app.dependency_overrides[get_async_session] = _override_async_session

    yield app

    app.dependency_overrides = original


# TestClient:
# - creates a background thread that spins up an event loop for running async code
# - it delegates FastAPI async code to that background thread and blocks the main thread until the async code finishes
# - this allows to run async code as normal sync code inside test functions


@pytest.fixture
def client_no_lifespan(app_deps_overridden: FastAPI) -> TestClient:
    return TestClient(app_deps_overridden)


@pytest.fixture
def client_lifespan(app_deps_overridden: FastAPI) -> Generator[TestClient]:
    with TestClient(app_deps_overridden) as tc:
        yield tc


def _auth_headers(uid: uuid.UUID) -> dict[str, str]:
    access_token = create_access_token(AccessTokenProvidedData(sub=uid))
    return {"Authorization": f"Bearer {access_token}"}
