"""study_sessions, session_topics, daily_study and streaks

Revision ID: 0005
Revises: 0004
Create Date: 2026-11-25
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0005"
down_revision: str | None = "0004"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "study_sessions",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("user_id", sa.Integer(), sa.ForeignKey("users.id"), nullable=False),
        sa.Column("started_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("ended_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("minutes", sa.Integer(), nullable=True),
        sa.Column("local_day", sa.Date(), nullable=False),
        sa.Column("auto_closed", sa.Boolean(), nullable=False, server_default=sa.false()),
        sa.Column("edited_at", sa.DateTime(timezone=True), nullable=True),
    )
    op.create_index("ix_study_sessions_user_id", "study_sessions", ["user_id"])
    op.create_index("ix_study_sessions_local_day", "study_sessions", ["local_day"])
    op.create_index(
        "uq_study_sessions_one_open",
        "study_sessions",
        ["user_id"],
        unique=True,
        postgresql_where=sa.text("ended_at IS NULL"),
        sqlite_where=sa.text("ended_at IS NULL"),
    )
    op.create_table(
        "session_topics",
        sa.Column("session_id", sa.Integer(), sa.ForeignKey("study_sessions.id"), primary_key=True),
        sa.Column("topic", sa.String(50), primary_key=True),
    )
    op.create_table(
        "daily_study",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("user_id", sa.Integer(), sa.ForeignKey("users.id"), nullable=False),
        sa.Column("local_day", sa.Date(), nullable=False),
        sa.Column("minutes", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("valid", sa.Boolean(), nullable=False, server_default=sa.false()),
        sa.UniqueConstraint("user_id", "local_day", name="uq_daily_study_user_day"),
    )
    op.create_index("ix_daily_study_user_id", "daily_study", ["user_id"])
    op.create_table(
        "streaks",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("user_id", sa.Integer(), sa.ForeignKey("users.id"), nullable=False, unique=True),
        sa.Column("current", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("record", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("last_valid_day", sa.Date(), nullable=True),
        sa.Column("days_without_study", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("closed_through", sa.Date(), nullable=True),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
    )


def downgrade() -> None:
    op.drop_table("streaks")
    op.drop_index("ix_daily_study_user_id", table_name="daily_study")
    op.drop_table("daily_study")
    op.drop_table("session_topics")
    op.drop_index("uq_study_sessions_one_open", table_name="study_sessions")
    op.drop_index("ix_study_sessions_local_day", table_name="study_sessions")
    op.drop_index("ix_study_sessions_user_id", table_name="study_sessions")
    op.drop_table("study_sessions")
