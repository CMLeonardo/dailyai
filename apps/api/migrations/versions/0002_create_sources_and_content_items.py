"""create sources and content_items

Revision ID: 0002
Revises: 0001
Create Date: 2026-10-31
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0002"
down_revision: str | None = "0001"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "sources",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("type", sa.String(30), nullable=False),
        sa.Column("name", sa.String(100), nullable=False, unique=True),
        sa.Column("url", sa.String(500), nullable=False),
        sa.Column("language", sa.String(10), nullable=False),
        sa.Column("active", sa.Boolean(), nullable=False, server_default=sa.true()),
        sa.Column("weight", sa.Float(), nullable=False, server_default="1.0"),
        sa.Column("max_items", sa.Integer(), nullable=False),
        sa.UniqueConstraint("type", "url", name="uq_sources_type_url"),
    )
    op.create_table(
        "content_items",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("source_id", sa.Integer(), sa.ForeignKey("sources.id"), nullable=False),
        sa.Column("canonical_url", sa.String(1000), nullable=False, unique=True),
        sa.Column("title_hash", sa.String(64), nullable=False),
        sa.Column("title", sa.String(500), nullable=False),
        sa.Column("author", sa.String(200), nullable=True),
        sa.Column("published_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("format", sa.String(20), nullable=False),
        sa.Column("language", sa.String(10), nullable=False),
        sa.Column("minutes", sa.Integer(), nullable=True),
        sa.Column("collected_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("topic", sa.String(50), nullable=True),
        sa.Column("level", sa.String(20), nullable=True),
        sa.Column("score", sa.Float(), nullable=True),
        sa.Column("summary_pt", sa.Text(), nullable=True),
    )
    op.create_index("ix_content_items_source_id", "content_items", ["source_id"])
    op.create_index("ix_content_items_title_hash", "content_items", ["title_hash"])
    op.create_index("ix_content_items_collected_at", "content_items", ["collected_at"])


def downgrade() -> None:
    op.drop_index("ix_content_items_collected_at", table_name="content_items")
    op.drop_index("ix_content_items_title_hash", table_name="content_items")
    op.drop_index("ix_content_items_source_id", table_name="content_items")
    op.drop_table("content_items")
    op.drop_table("sources")
