"""Runtime settings. Secrets are read from Docker secret files, never from code."""

import os
from dataclasses import dataclass
from pathlib import Path

from sqlalchemy.engine import URL

DEFAULT_PASSWORD_FILE = "/run/secrets/postgres_password"  # noqa: S105 - a path, not a secret


def read_secret(path: str | Path) -> str:
    return Path(path).read_text(encoding="utf-8").strip()


@dataclass(frozen=True)
class Settings:
    db_host: str
    db_port: int
    db_name: str
    db_user: str
    db_password_file: str

    @classmethod
    def from_env(cls) -> "Settings":
        return cls(
            db_host=os.environ.get("POSTGRES_HOST") or "db",
            db_port=int(os.environ.get("POSTGRES_PORT") or "5432"),
            db_name=os.environ.get("POSTGRES_DB") or "dailyai",
            db_user=os.environ.get("POSTGRES_USER") or "dailyai",
            db_password_file=os.environ.get("POSTGRES_PASSWORD_FILE") or DEFAULT_PASSWORD_FILE,
        )

    def database_url(self) -> URL:
        return URL.create(
            "postgresql+psycopg",
            username=self.db_user,
            password=read_secret(self.db_password_file),
            host=self.db_host,
            port=self.db_port,
            database=self.db_name,
        )
