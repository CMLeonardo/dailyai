"""content_items: excerpt and triage/summary tracking

Revision ID: 0003
Revises: 0002
Create Date: 2026-11-02
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0003"
down_revision: str | None = "0002"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column("content_items", sa.Column("excerpt", sa.Text(), nullable=True))
    op.add_column("content_items", sa.Column("relevant", sa.Boolean(), nullable=True))
    op.add_column(
        "content_items", sa.Column("triaged_at", sa.DateTime(timezone=True), nullable=True)
    )
    op.add_column(
        "content_items", sa.Column("summarized_at", sa.DateTime(timezone=True), nullable=True)
    )


def downgrade() -> None:
    op.drop_column("content_items", "summarized_at")
    op.drop_column("content_items", "triaged_at")
    op.drop_column("content_items", "relevant")
    op.drop_column("content_items", "excerpt")
