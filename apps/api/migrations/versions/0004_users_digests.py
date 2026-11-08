"""users, digests and digest_items

Revision ID: 0004
Revises: 0003
Create Date: 2026-11-03
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0004"
down_revision: str | None = "0003"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "users",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("name", sa.String(100), nullable=False),
        sa.Column("email", sa.String(320), nullable=True, unique=True),
        sa.Column("password_hash", sa.String(255), nullable=True),
        sa.Column("timezone", sa.String(64), nullable=False, server_default="America/Sao_Paulo"),
        sa.Column("push_hour", sa.Integer(), nullable=False, server_default="9"),
        sa.Column("topics", sa.JSON(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_table(
        "digests",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("user_id", sa.Integer(), sa.ForeignKey("users.id"), nullable=False),
        sa.Column("date", sa.Date(), nullable=False),
        sa.Column("status", sa.String(20), nullable=False),
        sa.Column("total_minutes", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("opening", sa.Text(), nullable=True),
        sa.Column("error", sa.String(200), nullable=True),
        sa.Column("generated_at", sa.DateTime(timezone=True), nullable=False),
        sa.UniqueConstraint("user_id", "date", name="uq_digests_user_date"),
    )
    op.create_index("ix_digests_user_id", "digests", ["user_id"])
    op.create_table(
        "digest_items",
        sa.Column("digest_id", sa.Integer(), sa.ForeignKey("digests.id"), primary_key=True),
        sa.Column("item_id", sa.Integer(), sa.ForeignKey("content_items.id"), primary_key=True),
        sa.Column("position", sa.Integer(), nullable=False),
        sa.Column("reason", sa.Text(), nullable=False),
        sa.Column("consumed_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("feedback", sa.String(10), nullable=True),
    )
    op.create_index("ix_digest_items_item_id", "digest_items", ["item_id"])


def downgrade() -> None:
    op.drop_index("ix_digest_items_item_id", table_name="digest_items")
    op.drop_table("digest_items")
    op.drop_index("ix_digests_user_id", table_name="digests")
    op.drop_table("digests")
    op.drop_table("users")
