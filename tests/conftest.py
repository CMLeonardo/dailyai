import pytest

from api.db import check_db


@pytest.fixture(scope="session")
def require_db() -> None:
    if not check_db():
        pytest.skip("Postgres not reachable; run inside the compose 'tests' service")
