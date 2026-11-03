"""Daily pills (digests) and their items. User-scoped: every row carries user_id."""

from datetime import date, datetime

from sqlalchemy import Date, DateTime, ForeignKey, Integer, String, Text, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column, relationship

from api.models.base import Base
from api.models.content import ContentItem


class Digest(Base):
    __tablename__ = "digests"
    __table_args__ = (UniqueConstraint("user_id", "date", name="uq_digests_user_date"),)

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id"), index=True)
    date: Mapped[date] = mapped_column(Date)  # local day in the user's timezone
    status: Mapped[str] = mapped_column(String(20))  # ready | failed
    total_minutes: Mapped[int] = mapped_column(Integer, default=0)
    opening: Mapped[str | None] = mapped_column(Text)
    error: Mapped[str | None] = mapped_column(String(200))
    generated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    items: Mapped[list["DigestItem"]] = relationship(
        order_by="DigestItem.position", cascade="all, delete-orphan"
    )


class DigestItem(Base):
    __tablename__ = "digest_items"

    digest_id: Mapped[int] = mapped_column(ForeignKey("digests.id"), primary_key=True)
    item_id: Mapped[int] = mapped_column(ForeignKey("content_items.id"), primary_key=True)
    position: Mapped[int] = mapped_column(Integer)
    reason: Mapped[str] = mapped_column(Text)  # why it was chosen, in Portuguese
    consumed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    feedback: Mapped[str | None] = mapped_column(String(10))  # up | down (later slice)
    item: Mapped[ContentItem] = relationship()
