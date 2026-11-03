import re
from collections.abc import Callable, Iterator
from pathlib import Path

import pytest
from alembic import command
from alembic.config import Config
from sqlalchemy import create_engine, text
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session, sessionmaker
from sqlalchemy.pool import StaticPool

from api.config import Settings
from api.db import check_db, get_engine
from api.models import Base

REPO_ROOT = Path(__file__).resolve().parents[1]
ALEMBIC_INI = REPO_ROOT / "apps" / "api" / "alembic.ini"


def alembic_config() -> Config:
    return Config(str(ALEMBIC_INI))


def _ensure_test_database() -> None:
    settings = Settings.from_env()
    if not re.fullmatch(r"[a-z_][a-z0-9_]*", settings.db_name):
        raise ValueError("unsafe database name")
    admin_url = settings.database_url().set(database="postgres")
    engine = create_engine(admin_url, isolation_level="AUTOCOMMIT")
    try:
        with engine.connect() as conn:
            exists = conn.execute(
                text("SELECT 1 FROM pg_database WHERE datname = :name"),
                {"name": settings.db_name},
            ).scalar()
            if not exists:
                conn.execute(text(f'CREATE DATABASE "{settings.db_name}"'))
    finally:
        engine.dispose()


@pytest.fixture(scope="session")
def require_db() -> None:
    """Creates the test database if needed and migrates it; skips without Postgres."""
    try:
        _ensure_test_database()
    except (SQLAlchemyError, OSError):
        pytest.skip("Postgres not reachable; run inside the compose 'tests' service")
    if not check_db():
        pytest.skip("Postgres not reachable; run inside the compose 'tests' service")
    command.upgrade(alembic_config(), "head")


@pytest.fixture
def pg_session_factory(require_db: None) -> Iterator[Callable[[], Session]]:
    """Sessions inside one outer transaction that is rolled back after the test."""
    connection = get_engine().connect()
    outer = connection.begin()
    try:
        yield lambda: Session(
            bind=connection, join_transaction_mode="create_savepoint", expire_on_commit=False
        )
    finally:
        outer.rollback()
        connection.close()


@pytest.fixture
def sqlite_session_factory() -> Callable[[], Session]:
    # One shared connection: the FastAPI TestClient runs the app in another thread.
    engine = create_engine(
        "sqlite://", poolclass=StaticPool, connect_args={"check_same_thread": False}
    )
    Base.metadata.create_all(engine)
    return sessionmaker(engine, expire_on_commit=False)
