import datetime as dt
import uuid
from typing import Literal

import anyio
from argon2.exceptions import InvalidHashError, VerifyMismatchError
from pydantic import UUID4
from sqlalchemy import exists, select
from sqlalchemy.exc import MultipleResultsFound, NoResultFound
from sqlalchemy.ext.asyncio import AsyncSession

from untitled_python_project_1.users import ph
from untitled_python_project_1.users.exceptions import UserNotFoundError
from untitled_python_project_1.users.models import User
from untitled_python_project_1.users.schemas import (
    UserDBRow,
    UserGeneratedData,
    UserIn,
    UserOptionalIn,
    UserOptionalProvidedData,
    UserOut,
    UserProvidedData,
)

# def get_mocked_user_database() -> dict[UUID4, UserDBRow]:
#     fake_users: dict[UUID4, UserDBRow] = {}
#     fake_uid = uuid.uuid4()
#     fake_users[fake_uid] = {
#         "uuid4": fake_uid,
#         "first_name": "Łukasz María Jean-Luc",
#         "surname": "François O'Connor",
#         "username": "nioch000_",
#         "email": "bob@minion.lepuczi",
#         "hashed_password": hash_password("King Bob"),
#         "is_active": True,
#         "created_at": dt.datetime.now(tz=dt.UTC),
#         "modified_at": dt.datetime.now(tz=dt.UTC),
#     }
#     return fake_users


# async def create_users(async_session: AsyncSession) -> bool:
#     async with async_connection.cursor() as acur:
#         await acur.execute(sql.SQL(uc.TABLE_SQL_CREATE))
#         query = sql.SQL("SELECT to_regclass('public.{table}') IS NOT NULL").format(
#             table=sql.Identifier(uc.TABLE_NAME)
#         )
#         # print(query.as_string())
#         await acur.execute(query)
#         row = await acur.fetchone()
#         if row is None:
#             raise RuntimeError("Could not verify users table creation")
#         return cast("bool", row[0])


async def get_all_users(async_session: AsyncSession) -> list[UserOut]:
    # query = sql.SQL("SELECT * FROM {}").format(sql.Identifier(uc.TABLE_NAME))
    # # print(query.as_string())
    # async with async_connection.cursor(row_factory=class_row(UserOut)) as acur:
    #     await acur.execute(query)
    #     return await acur.fetchall()
    stmt = select(User)
    result = await async_session.execute(stmt)
    return [UserOut.model_validate(user) for user in result.scalars().all()]


async def get_user(async_session: AsyncSession, uid: UUID4) -> UserOut | None:
    # query = sql.SQL("SELECT * FROM {} where uid = %s").format(sql.Identifier(uc.TABLE_NAME))
    # # print(query.as_string())
    # async with async_connection.cursor(row_factory=class_row(UserOut)) as acur:
    #     await acur.execute(query, (uid,))
    #     return await acur.fetchone()
    result = await async_session.get(User, uid)
    return UserOut.model_validate(result) if result is not None else None


async def get_user_by_username_or_email(
    async_session: AsyncSession, username_or_email: str, mode: Literal["username", "email"]
) -> UserOut | None:
    match mode:
        case "username":
            username = username_or_email
            stmt = select(User).where(User.username == username)
        case "email":
            email = username_or_email
            stmt = select(User).where(User.email == email)
    result = await async_session.execute(stmt)
    try:
        user = result.scalars().one()
    except NoResultFound:
        return None
    except MultipleResultsFound as exc:
        raise AssertionError(
            "Database column with unique constraint returned non-unique results"
        ) from exc
    else:
        return UserOut.model_validate(user)


async def create_user(async_session: AsyncSession, user_in: UserIn) -> UserOut:
    hashed_password = await anyio.to_thread.run_sync(ph.hash, user_in.password.get_secret_value())
    provided_data: UserProvidedData = {
        "first_name": user_in.first_name,
        "surname": user_in.surname,
        "username": user_in.username,
        "email": user_in.email,
        "hashed_password": hashed_password,
    }
    generated_data: UserGeneratedData = {
        "uid": uuid.uuid4(),
        "is_active": True,
        "created_at": dt.datetime.now(tz=dt.UTC),
        "modified_at": dt.datetime.now(tz=dt.UTC),
    }
    new_user_data: UserDBRow = {**provided_data, **generated_data}
    # query = sql.SQL("INSERT INTO {table} ({fields}) VALUES ({placeholders}) RETURNING *").format(
    #     table=sql.Identifier(uc.TABLE_NAME),
    #     fields=sql.SQL(",").join([sql.Identifier(field_name) for field_name in new_user_data]),
    #     placeholders=sql.SQL(",").join(sql.Placeholder() * len(new_user_data)),
    # )
    # # print(query.as_string())
    # async with async_connection.cursor(row_factory=class_row(UserOut)) as acur:
    #     await acur.execute(query, list(new_user_data.values()))
    #     row = await acur.fetchone()
    #     if row is None:
    #         raise AssertionError("INSERT ... RETURNING * returned None")
    #     return row
    new_user = User(**new_user_data)
    async_session.add(new_user)
    await async_session.commit()
    await async_session.refresh(new_user)
    return UserOut.model_validate(new_user)


async def update_user(async_session: AsyncSession, uid: UUID4, updated_user: UserIn) -> UserOut:
    # hashed_password = hash_password(updated_user.password.get_secret_value())
    # updated_data: UserProvidedData = {
    #     "first_name": updated_user.first_name,
    #     "surname": updated_user.surname,
    #     "username": updated_user.username,
    #     "email": updated_user.email,
    #     "hashed_password": hashed_password,
    # }
    # final_data = {**updated_data}
    # final_data["modified_at"] = dt.datetime.now(tz=dt.UTC)
    # query = sql.SQL("UPDATE {table} SET {kvpairs} WHERE uid=%s RETURNING *").format(
    #     table=sql.Identifier(uc.TABLE_NAME),
    #     kvpairs=sql.SQL(",").join(
    #         sql.SQL("=").join([sql.Identifier(field_name), sql.Placeholder()])
    #         for field_name in final_data
    #     ),
    # )
    # # print(query.as_string())
    # async with async_connection.cursor(row_factory=class_row(UserOut)) as acur:
    #     await acur.execute(query, [*final_data.values(), uid])
    #     row = await acur.fetchone()
    #     if row is None:
    #         # we assume that the case with non-existent UID is handled in the dependencies.py
    #         raise AssertionError("UPDATE ... RETURNING * returned None")
    #     return row
    user = await async_session.get(User, uid)
    if user is None:
        raise UserNotFoundError(uid)
    user.first_name = updated_user.first_name
    user.surname = updated_user.surname
    user.username = updated_user.username
    user.email = updated_user.email
    user.hashed_password = await anyio.to_thread.run_sync(
        ph.hash, updated_user.password.get_secret_value()
    )
    user.modified_at = dt.datetime.now(tz=dt.UTC)
    await async_session.commit()
    await async_session.refresh(user)
    return UserOut.model_validate(user)


async def partially_update_user(
    async_session: AsyncSession, uid: UUID4, partially_updated_user: UserOptionalIn
) -> UserOut:
    hashed_password = (
        (
            await anyio.to_thread.run_sync(
                ph.hash, partially_updated_user.password.get_secret_value()
            )
        )
        if partially_updated_user.password is not None
        else None
    )
    partially_updated_data: UserOptionalProvidedData = {
        "first_name": partially_updated_user.first_name,
        "surname": partially_updated_user.surname,
        "username": partially_updated_user.username,
        "email": partially_updated_user.email,
        "hashed_password": hashed_password,
    }
    not_none = {k: v for k, v in partially_updated_data.items() if v is not None}
    not_none["modified_at"] = dt.datetime.now(tz=dt.UTC)
    # query = sql.SQL("UPDATE {table} SET {kvpairs} WHERE uid=%s RETURNING *").format(
    #     table=sql.Identifier(uc.TABLE_NAME),
    #     kvpairs=sql.SQL(",").join(
    #         sql.SQL("=").join([sql.Identifier(field_name), sql.Placeholder()])
    #         for field_name in not_none
    #     ),
    # )
    # # print(query.as_string())
    # async with async_connection.cursor(row_factory=class_row(UserOut)) as acur:
    #     await acur.execute(query, [*not_none.values(), uid])
    #     row = await acur.fetchone()
    #     if row is None:
    #         # we assume that case with non-existent UID is handled in the dependencies.py
    #         raise AssertionError("UPDATE ... RETURNING * returned None")
    #     return row
    user = await async_session.get(User, uid)
    if user is None:
        raise UserNotFoundError(uid)
    for field, value in not_none.items():
        setattr(user, field, value)
    await async_session.commit()
    await async_session.refresh(user)
    return UserOut.model_validate(user)


async def delete_user(async_session: AsyncSession, uid: UUID4) -> UserOut:
    # query = sql.SQL("DELETE FROM {table} where uid=%s RETURNING *").format(
    #     table=sql.Identifier(uc.TABLE_NAME)
    # )
    # # print(query.as_string())
    # async with async_connection.cursor(row_factory=class_row(UserOut)) as acur:
    #     await acur.execute(query, (uid,))
    #     row = await acur.fetchone()
    #     if row is None:
    #         # we assume that case with non-existent UID is handled in the dependencies.py
    #         raise AssertionError("DELETE ... RETURNING * returned None")
    #     return row
    user = await async_session.get(User, uid)
    if user is None:
        raise UserNotFoundError(uid)
    deleted_user = UserOut.model_validate(user)
    await async_session.delete(user)
    await async_session.commit()
    return deleted_user


async def is_user_active(async_session: AsyncSession, uid: UUID4) -> bool | None:
    result = await async_session.execute(select(User.is_active).where(User.uid == uid))
    try:
        is_active = result.scalar_one()
    except NoResultFound:
        return None
    except MultipleResultsFound as exc:
        raise AssertionError("Unique primary key returned multiple results") from exc
    else:
        return is_active


async def is_user_public(async_session: AsyncSession, uid: UUID4) -> bool:
    # TODO
    return False


async def is_username_taken(
    async_session: AsyncSession, username: str, existing_uid: UUID4 | None
) -> bool:
    # return await row_exists_distinct_from(
    #     async_connection,
    #     get_select_exists_query(uc.TABLE_NAME, "username", distinct_from="uid"),
    #     username,
    #     existing_uid,
    # )
    result = await async_session.scalar(
        exists().where(User.username == username, User.uid.is_distinct_from(existing_uid)).select()
    )
    return result if result is not None else False


async def is_email_taken(
    async_session: AsyncSession, email: str, existing_uid: UUID4 | None
) -> bool:
    # return await row_exists_distinct_from(
    #     async_connection,
    #     get_select_exists_query(uc.TABLE_NAME, "email", distinct_from="uid"),
    #     email,
    #     existing_uid,
    # )
    result = await async_session.scalar(
        exists().where(User.email == email, User.uid.is_distinct_from(existing_uid)).select()
    )
    return result if result is not None else False


async def uid_exists(async_session: AsyncSession, uid: UUID4) -> bool:
    # return await row_exists(async_connection, get_select_exists_query(uc.TABLE_NAME, "uid"), uid)
    result = await async_session.scalar(exists().where(User.uid == uid).select())
    return result if result is not None else False


async def check_user_password(async_session: AsyncSession, uid: UUID4, password: str) -> bool:
    user = await async_session.get(User, uid)
    if user is None:
        raise UserNotFoundError(uid)

    try:
        # verify() returns True or raises an exception
        # it's a slow CPU-bound operation
        # run it in a separate thread to not block the event loop
        # according to the docs, argon2-cffi releases the GIL
        await anyio.to_thread.run_sync(ph.verify, user.hashed_password, password)
    except (VerifyMismatchError, InvalidHashError):
        return False

    if ph.check_needs_rehash(user.hashed_password):
        # in case params of current ph changed compared to params of ph that generated the given hash,
        # rehash the password so that the new hash matches the params of current ph
        # hash() is again a slow operation -> offload it
        user.hashed_password = await anyio.to_thread.run_sync(ph.hash, password)
        await async_session.commit()
    return True
