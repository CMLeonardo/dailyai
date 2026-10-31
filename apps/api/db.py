"""Database engine and connectivity check."""

import logging
from functools import lru_cache

from sqlalchemy import Engine, create_engine, text
from sqlalchemy.exc import SQLAlchemyError

from api.config import Settings

logger = logging.getLogger(__name__)


@lru_cache(maxsize=1)
def get_engine() -> Engine:
    url = Settings.from_env().database_url()
    return create_engine(url, pool_pre_ping=True, connect_args={"connect_timeout": 3})


def check_db() -> bool:
    try:
        with get_engine().connect() as conn:
            conn.execute(text("SELECT 1"))
    except (SQLAlchemyError, OSError) as exc:
        # Log only the exception type: messages may carry connection details.
        logger.warning("database check failed: %s", type(exc).__name__)
        return False
    return True
