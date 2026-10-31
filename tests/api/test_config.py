from pathlib import Path

import pytest

from api.config import Settings


def test_password_read_from_secret_file(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    secret = tmp_path / "postgres_password"
    secret.write_text("s3cr3t-p@ss\n", encoding="utf-8")
    monkeypatch.setenv("POSTGRES_PASSWORD_FILE", str(secret))
    monkeypatch.setenv("POSTGRES_HOST", "db")

    url = Settings.from_env().database_url()

    assert url.password == "s3cr3t-p@ss"  # noqa: S105 - test fixture value
    assert url.host == "db"
    assert url.drivername == "postgresql+psycopg"
