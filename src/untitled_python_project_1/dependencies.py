from collections.abc import AsyncGenerator

from sqlalchemy.ext.asyncio import AsyncSession

from untitled_python_project_1.database import asession_maker

# async def get_async_connection(request: Request) -> AsyncGenerator[AsyncConnection]:
#     apool: AsyncConnectionPool = request.app.state.apool
#     async with apool.connection() as aconn:
#         yield aconn


async def get_async_session() -> AsyncGenerator[AsyncSession]:
    # session cached per request, not globally
    async with asession_maker() as asession:
        yield asession
