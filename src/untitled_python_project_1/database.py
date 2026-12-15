from sqlalchemy import MetaData
from sqlalchemy.ext.asyncio import AsyncAttrs, async_sessionmaker, create_async_engine
from sqlalchemy.orm import DeclarativeBase

from untitled_python_project_1.config import GlobalSettings

POSTGRES_NAMING_CONVENTION = {
    "ix": "ix_%(column_0_label)s",
    "uq": "uq_%(table_name)s_%(column_0_name)s",
    "ck": "ck_%(table_name)s_%(constraint_name)s",
    "fk": "fk_%(table_name)s_%(column_0_name)s_%(referred_table_name)s",
    "pk": "pk_%(table_name)s",
}


class Base(AsyncAttrs, DeclarativeBase):
    metadata = MetaData(naming_convention=POSTGRES_NAMING_CONVENTION)


aengine = create_async_engine(
    GlobalSettings.get_global_settings().get_db_url_psycopg_async_dialect,
    echo=True,
)


asession_maker = async_sessionmaker(aengine, expire_on_commit=False)


async def init_models() -> None:
    # make sure all models are registered before create_all runs
    from untitled_python_project_1.auth import models as _auth_models  # noqa: F401, PLC0415  # pragma: no cover
    from untitled_python_project_1.chats import models as _chats_models  # noqa: F401, PLC0415  # pragma: no cover
    from untitled_python_project_1.users import models as _users_models  # noqa: F401, PLC0415  # pragma: no cover

    async with aengine.begin() as aconn:  # pragma: no cover
        # await aconn.run_sync(Base.metadata.drop_all)  # pragma: no cover
        await aconn.run_sync(Base.metadata.create_all)  # pragma: no cover
