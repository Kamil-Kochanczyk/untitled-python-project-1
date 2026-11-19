import datetime as dt
import uuid

from sqlalchemy import Boolean, DateTime, String, Uuid
from sqlalchemy.orm import Mapped, mapped_column

import untitled_python_project_1.users.constants as uc
from untitled_python_project_1.database import Base


class User(Base):
    __tablename__ = "users"
    __table_args__ = {"schema": "public"}  # noqa: RUF012

    uid: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default=uuid.uuid4)
    first_name: Mapped[str] = mapped_column(String(uc.MAX_LEN_FIRST_NAME), nullable=False)
    surname: Mapped[str] = mapped_column(String(uc.MAX_LEN_SURNAME), nullable=False)
    username: Mapped[str] = mapped_column(String(uc.MAX_LEN_USERNAME), nullable=False, unique=True)
    email: Mapped[str] = mapped_column(String(uc.MAX_LEN_EMAIL), nullable=False, unique=True)
    hashed_password: Mapped[str] = mapped_column(String(uc.MAX_LEN_HASHED_PASSWORD), nullable=False)
    is_active: Mapped[bool] = mapped_column(Boolean, nullable=False)

    # calcualted in Python, not on SQL server
    created_at: Mapped[dt.datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=lambda: dt.datetime.now(tz=dt.UTC)
    )

    # calculated in Python, not on SQL server
    modified_at: Mapped[dt.datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        default=lambda: dt.datetime.now(tz=dt.UTC),
        onupdate=lambda: dt.datetime.now(tz=dt.UTC),
    )

    def __repr__(self) -> str:
        return f"User(uid={self.uid!r}, username={self.username!r}, email={self.email!r})"
