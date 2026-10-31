import pytest
from alembic import command
from sqlalchemy import inspect

from api.db import get_engine
from tests.conftest import alembic_config

EXPECTED_COLUMNS = {
    "id",
    "stage",
    "model",
    "status",
    "started_at",
    "finished_at",
    "input_tokens",
    "output_tokens",
    "cache_read_tokens",
    "cache_creation_tokens",
    "cost_usd",
    "error",
}


@pytest.mark.integration
@pytest.mark.usefixtures("require_db")
def test_migration_creates_agent_runs() -> None:
    columns = {c["name"] for c in inspect(get_engine()).get_columns("agent_runs")}
    assert columns == EXPECTED_COLUMNS


@pytest.mark.integration
@pytest.mark.usefixtures("require_db")
def test_migrations_downgrade_and_upgrade_roundtrip() -> None:
    config = alembic_config()
    command.downgrade(config, "base")
    assert not inspect(get_engine()).has_table("agent_runs")
    command.upgrade(config, "head")
    assert inspect(get_engine()).has_table("agent_runs")
