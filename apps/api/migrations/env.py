"""Alembic environment. The URL comes from Settings (password from the Docker secret).

Tests may pass an open connection via `config.attributes["connection"]`.
"""

from alembic import context
from sqlalchemy import Connection

from api.db import get_engine
from api.models import Base

target_metadata = Base.metadata


def _run(connection: Connection) -> None:
    context.configure(connection=connection, target_metadata=target_metadata)
    with context.begin_transaction():
        context.run_migrations()


def run_migrations_online() -> None:
    connection = context.config.attributes.get("connection")
    if connection is not None:
        _run(connection)
        return
    with get_engine().connect() as conn:
        _run(conn)


if context.is_offline_mode():
    raise RuntimeError("Offline migrations are not supported")
run_migrations_online()
