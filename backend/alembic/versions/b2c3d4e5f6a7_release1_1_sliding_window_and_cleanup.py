"""release1_1_sliding_window_and_cleanup

Revision ID: b2c3d4e5f6a7
Revises: a1b2c3d4e5f6
Create Date: 2026-12-31 10:15:00.000000
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "b2c3d4e5f6a7"
down_revision: str | Sequence[str] | None = "a1b2c3d4e5f6"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column(
        "rate_limit_buckets",
        sa.Column("prev_window_start", sa.DateTime(timezone=True), nullable=True),
    )
    op.add_column(
        "rate_limit_buckets",
        sa.Column("prev_count", sa.Integer(), server_default="0", nullable=False),
    )
    op.create_index(
        "idx_rate_limit_buckets_window_start",
        "rate_limit_buckets",
        ["window_start"],
    )


def downgrade() -> None:
    op.drop_index("idx_rate_limit_buckets_window_start", table_name="rate_limit_buckets")
    op.drop_column("rate_limit_buckets", "prev_count")
    op.drop_column("rate_limit_buckets", "prev_window_start")
