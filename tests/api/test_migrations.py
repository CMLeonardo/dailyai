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
def test_migration_creates_content_tables_with_unique_url() -> None:
    inspector = inspect(get_engine())
    assert inspector.has_table("sources")
    columns = {c["name"] for c in inspector.get_columns("content_items")}
    assert {"canonical_url", "title_hash", "minutes", "summary_pt", "source_id"} <= columns
    assert {"excerpt", "relevant", "triaged_at", "summarized_at"} <= columns
    unique_columns = [u["column_names"] for u in inspector.get_unique_constraints("content_items")]
    assert ["canonical_url"] in unique_columns


@pytest.mark.integration
@pytest.mark.usefixtures("require_db")
def test_migration_creates_users_and_digests() -> None:
    inspector = inspect(get_engine())
    assert {"users", "digests", "digest_items"} <= set(inspector.get_table_names())
    unique = [u["column_names"] for u in inspector.get_unique_constraints("digests")]
    assert ["user_id", "date"] in unique
    assert {"user_id"} <= {c["name"] for c in inspector.get_columns("digests")}


@pytest.mark.integration
@pytest.mark.usefixtures("require_db")
def test_migration_creates_study_tables() -> None:
    inspector = inspect(get_engine())
    assert {"study_sessions", "session_topics", "daily_study", "streaks"} <= set(
        inspector.get_table_names()
    )
    unique = [u["column_names"] for u in inspector.get_unique_constraints("daily_study")]
    assert ["user_id", "local_day"] in unique


@pytest.mark.integration
@pytest.mark.usefixtures("require_db")
def test_migrations_downgrade_and_upgrade_roundtrip() -> None:
    config = alembic_config()
    command.downgrade(config, "base")
    assert not inspect(get_engine()).has_table("agent_runs")
    command.upgrade(config, "head")
    assert inspect(get_engine()).has_table("agent_runs")
