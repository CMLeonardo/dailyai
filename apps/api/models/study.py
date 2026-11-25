"""Study sessions and streak (ofensiva). User-scoped: every table carries user_id."""

from datetime import date, datetime

from sqlalchemy import (
    Boolean,
    Date,
    DateTime,
    ForeignKey,
    Index,
    Integer,
    String,
    UniqueConstraint,
    text,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from api.models.base import Base


class StudySession(Base):
    __tablename__ = "study_sessions"
    __table_args__ = (
        # At most one open session per user.
        Index(
            "uq_study_sessions_one_open",
            "user_id",
            unique=True,
            postgresql_where=text("ended_at IS NULL"),
            sqlite_where=text("ended_at IS NULL"),
        ),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id"), index=True)
    started_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    ended_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    minutes: Mapped[int | None] = mapped_column(Integer)
    # Local day (user's timezone) when the session started: it counts for that day.
    local_day: Mapped[date] = mapped_column(Date, index=True)
    auto_closed: Mapped[bool] = mapped_column(Boolean, default=False)
    edited_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    topics: Mapped[list["SessionTopic"]] = relationship(cascade="all, delete-orphan")


class SessionTopic(Base):
    __tablename__ = "session_topics"

    session_id: Mapped[int] = mapped_column(ForeignKey("study_sessions.id"), primary_key=True)
    topic: Mapped[str] = mapped_column(String(50), primary_key=True)


class DailyStudy(Base):
    __tablename__ = "daily_study"
    __table_args__ = (UniqueConstraint("user_id", "local_day", name="uq_daily_study_user_day"),)

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id"), index=True)
    local_day: Mapped[date] = mapped_column(Date)
    minutes: Mapped[int] = mapped_column(Integer, default=0)
    valid: Mapped[bool] = mapped_column(Boolean, default=False)  # minutes >= 15


class Streak(Base):
    __tablename__ = "streaks"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id"), unique=True)
    current: Mapped[int] = mapped_column(Integer, default=0)
    record: Mapped[int] = mapped_column(Integer, default=0)  # never decreases
    last_valid_day: Mapped[date | None] = mapped_column(Date)
    days_without_study: Mapped[int] = mapped_column(Integer, default=0)
    closed_through: Mapped[date | None] = mapped_column(Date)  # last fully closed local day
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
