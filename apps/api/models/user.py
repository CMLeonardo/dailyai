"""Users. Personal phase: one row (the owner); auth fields are filled in the login phase."""

from datetime import datetime
from typing import Any

from sqlalchemy import JSON, DateTime, Integer, String
from sqlalchemy.orm import Mapped, mapped_column

from api.models.base import Base

DEFAULT_TIMEZONE = "America/Sao_Paulo"


class User(Base):
    __tablename__ = "users"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    name: Mapped[str] = mapped_column(String(100))
    email: Mapped[str | None] = mapped_column(String(320), unique=True)
    password_hash: Mapped[str | None] = mapped_column(String(255))  # Argon2, login phase
    timezone: Mapped[str] = mapped_column(String(64), default=DEFAULT_TIMEZONE)
    push_hour: Mapped[int] = mapped_column(Integer, default=9)
    topics: Mapped[list[Any] | None] = mapped_column(JSON)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
