"""Security and rate-limiting persistence models."""

from datetime import datetime

from sqlalchemy import DateTime, Index, Integer, String
from sqlalchemy.orm import Mapped, mapped_column

from app.database.base import Base


class RateLimitBucket(Base):
    """Shared sliding-window rate-limit counter for administrative mutations."""

    __tablename__ = "rate_limit_buckets"
    __table_args__ = (
        Index("idx_rate_limit_buckets_window_start", "window_start"),
    )

    bucket_key: Mapped[str] = mapped_column(String(128), primary_key=True)
    window_start: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False
    )
    request_count: Mapped[int] = mapped_column(Integer, nullable=False, default=1)
    prev_window_start: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    prev_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
