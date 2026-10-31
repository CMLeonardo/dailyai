import pytest
from sqlalchemy import text

from api.db import get_engine


@pytest.mark.integration
@pytest.mark.usefixtures("require_db")
def test_db_connection_select_1() -> None:
    with get_engine().connect() as conn:
        assert conn.execute(text("SELECT 1")).scalar_one() == 1
