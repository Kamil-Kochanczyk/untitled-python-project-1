from __future__ import annotations

import datetime as dt
import secrets
import uuid
from collections.abc import Iterable

from factory import faker
from factory.alchemy import SQLAlchemyModelFactory
from factory.declarations import Iterator, LazyAttribute, LazyFunction, SubFactory
from factory.helpers import post_generation

from untitled_python_project_1.auth.config import AuthSettings
from untitled_python_project_1.auth.constants import NBYTES_REFRESH_TOKEN
from untitled_python_project_1.auth.models import RefreshToken, SessionFamily
from untitled_python_project_1.auth.utils import hash_token
from untitled_python_project_1.chats.constants import MAX_LEN_MESSAGE_CONTENT
from untitled_python_project_1.chats.models import Chat, ChatsUsers, ChatType, Message
from untitled_python_project_1.users import ph
from untitled_python_project_1.users.models import User

# factory boy's declaration helpers are untyped
# mypy: disable-error-code="no-untyped-call, untyped-decorator"


class BaseFactory(SQLAlchemyModelFactory):
    class Meta:
        abstract = True
        # after creating the object (in case of the default CREATE stragety) flush it instead of committing it
        sqlalchemy_session_persistence = "flush"


class UserFactory(BaseFactory):
    class Meta:
        model = User

    class Params:
        # fields not saved in the database go here
        password = "Strong-password-123!"  # noqa: S105

    uid = LazyFunction(uuid.uuid4)
    username = faker.Faker("user_name")
    email = faker.Faker("email")
    hashed_password = LazyAttribute(lambda obj: ph.hash(obj.password))
    is_active = True
    created_at = LazyFunction(lambda: dt.datetime.now(tz=dt.UTC))
    modified_at = LazyFunction(lambda: dt.datetime.now(tz=dt.UTC))

    @post_generation
    def session_families(
        self,
        create: bool,  # noqa: FBT001
        extracted: Iterable[SessionFamily] | None,
        **_kwargs: object,
    ) -> None:
        del _kwargs
        if (not create) or (not extracted):
            # case: UserFactory()
            return
        # case: UserFactory(session_families=[sf1, sf2, ...])
        self.session_families.extend(extracted)

    @post_generation
    def chats_users(
        self,
        create: bool,  # noqa: FBT001
        extracted: Iterable[ChatsUsers] | None,
        **_kwargs: object,
    ) -> None:
        del _kwargs
        if (not create) or (not extracted):
            # case: UserFactory()
            return
        # case: UserFactory(chats_users=[cu1, cu2, ...])
        self.chats_users.extend(extracted)

    @post_generation
    def messages(
        self,
        create: bool,  # noqa: FBT001
        extracted: Iterable[Message] | None,
        **_kwargs: object,
    ) -> None:
        del _kwargs
        if (not create) or (not extracted):
            # case: UserFactory()
            return
        # case: UserFactory(messages=[m1, m2, ...])
        self.messages.extend(extracted)


class SessionFamilyFactory(BaseFactory):
    class Meta:
        model = SessionFamily

    sfid = LazyFunction(uuid.uuid4)
    user = SubFactory(UserFactory)
    is_revoked = False
    created_at = LazyFunction(lambda: dt.datetime.now(tz=dt.UTC))

    @post_generation
    def refresh_tokens(
        self,
        create: bool,  # noqa: FBT001
        extracted: Iterable[RefreshToken] | None,
        **_kwargs: object,
    ) -> None:
        del _kwargs
        if (not create) or (not extracted):
            return
        self.refresh_tokens.extend(extracted)


class RefreshTokenFactory(BaseFactory):
    class Meta:
        model = RefreshToken

    class Params:
        refresh_token = LazyFunction(lambda: secrets.token_urlsafe(NBYTES_REFRESH_TOKEN))

    rtid = LazyFunction(uuid.uuid4)
    session_family = SubFactory(SessionFamilyFactory)
    hashed_rt = LazyAttribute(lambda obj: hash_token(obj.refresh_token))
    created_at = LazyFunction(lambda: dt.datetime.now(tz=dt.UTC))
    expires_at = LazyAttribute(
        lambda obj: (
            obj.created_at
            + dt.timedelta(days=AuthSettings.get_auth_settings().refresh_token_expire_days)
        )
    )
    used_at = None
    successor_encrypted = None
    successor = None
    parent = None


class ChatFactory(BaseFactory):
    class Meta:
        model = Chat

    cid = LazyFunction(uuid.uuid4)
    name = LazyAttribute(lambda obj: obj.type.value if obj.type == ChatType.GROUP else None)
    type = Iterator(ChatType)
    created_at = LazyFunction(lambda: dt.datetime.now(tz=dt.UTC))

    @post_generation
    def chats_users(
        self,
        create: bool,  # noqa: FBT001
        extracted: Iterable[ChatsUsers] | None,
        **_kwargs: object,
    ) -> None:
        del _kwargs
        if (not create) or (not extracted):
            return
        self.chats_users.extend(extracted)

    @post_generation
    def messages(
        self,
        create: bool,  # noqa: FBT001
        extracted: Iterable[Message] | None,
        **_kwargs: object,
    ) -> None:
        del _kwargs
        if (not create) or (not extracted):
            return
        self.messages.extend(extracted)


class ChatsUsersFactory(BaseFactory):
    class Meta:
        model = ChatsUsers

    chat = SubFactory(ChatFactory)
    user = SubFactory(UserFactory)
    joined_at = LazyFunction(lambda: dt.datetime.now(tz=dt.UTC))


class MessageFactory(BaseFactory):
    class Meta:
        model = Message

    chat = SubFactory(ChatFactory)
    user = SubFactory(UserFactory)
    content = faker.Faker("text", max_nb_chars=MAX_LEN_MESSAGE_CONTENT // 2)
    created_at = LazyFunction(lambda: dt.datetime.now(tz=dt.UTC))
    modified_at = None
