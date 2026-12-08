import datetime as dt

from sqlalchemy import create_engine, delete, func, select, update
from sqlalchemy.orm import sessionmaker

import untitled_python_project_1.auth.models as _auth_models
import untitled_python_project_1.chats.models as _chats_models  # noqa: F401
import untitled_python_project_1.users.models as _users_models  # noqa: F401
from untitled_python_project_1.auth.config import AuthSettings
from untitled_python_project_1.celery import celery_app, celery_logger
from untitled_python_project_1.config import GlobalSettings

engine = create_engine(
    GlobalSettings.get_global_settings().get_db_url_psycopg_dialect,
    echo=True,
    connect_args={"connect_timeout": 10},
)

Session = sessionmaker(bind=engine)


@celery_app.task
def clean_expired_session_families() -> None:
    with Session() as session:
        # deletes session families with no non-expired refresh tokens or with 0 refresh tokens in total
        # also deletes the associated refresh tokens due to cascading behavior set up in the database schemas
        # DELETE FROM session_families
        # WHERE NOT EXISTS (
        #     SELECT refresh_tokens.rtid
        #     FROM refresh_tokens
        #     WHERE refresh_tokens.sfid = session_families.sfid
        #       AND refresh_tokens.expires_at > now()
        # )
        # RETURNING session_families.sfid;
        has_valid = (
            select(_auth_models.RefreshToken.rtid)
            .where(
                _auth_models.RefreshToken.sfid == _auth_models.SessionFamily.sfid,
                _auth_models.RefreshToken.expires_at > func.now(),
            )
            .exists()
        )
        stmt = (
            delete(_auth_models.SessionFamily)
            .where(~has_valid)
            .execution_options(synchronize_session=False)
            .returning(_auth_models.SessionFamily.sfid)
        )
        rows = session.scalars(stmt).all()
        for sf in rows:
            celery_logger.info(sf)
        session.commit()


@celery_app.task
def clean_revoked_session_families() -> None:
    with Session() as session:
        stmt = (
            delete(_auth_models.SessionFamily)
            .where(_auth_models.SessionFamily.is_revoked)
            .returning(_auth_models.SessionFamily.sfid)
        )
        rows = session.scalars(stmt).all()
        for sf in rows:
            celery_logger.info(sf)
        session.commit()


@celery_app.task
def clean_successors_after_grace_period() -> None:
    with Session() as session:
        now = dt.datetime.now(tz=dt.UTC)
        grace_period = dt.timedelta(
            seconds=AuthSettings.get_auth_settings().refresh_token_grace_sec
        )
        stmt = (
            update(_auth_models.RefreshToken)
            .where(
                _auth_models.RefreshToken.used_at <= (now - grace_period),
                _auth_models.RefreshToken.successor_id.is_not(None),
            )
            .values(successor_id=None, successor_encrypted=None)
            .returning(_auth_models.RefreshToken.rtid)
        )
        rows = session.scalars(stmt).all()
        for refresh_token_id in rows:
            celery_logger.info(refresh_token_id)
        session.commit()


def main() -> None:
    try:
        clean_expired_session_families()
        clean_revoked_session_families()
        clean_successors_after_grace_period()
    finally:
        engine.dispose()


if __name__ == "__main__":
    main()
