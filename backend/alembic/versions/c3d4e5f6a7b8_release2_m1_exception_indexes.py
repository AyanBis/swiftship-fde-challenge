"""release2_m1_exception_indexes

Revision ID: c3d4e5f6a7b8
Revises: b2c3d4e5f6a7
Create Date: 2026-12-31 11:00:00.000000
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "c3d4e5f6a7b8"
down_revision: str | Sequence[str] | None = "b2c3d4e5f6a7"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_index(
        "ix_exceptions_detected_at",
        "exceptions",
        [sa.text("detected_at DESC")],
    )
    op.create_index(
        "ix_exceptions_carrier_detected",
        "exceptions",
        ["carrier_code", sa.text("detected_at DESC")],
    )
    op.create_index(
        "ix_exceptions_status_detected",
        "exceptions",
        ["status", sa.text("detected_at DESC")],
    )


def downgrade() -> None:
    op.drop_index("ix_exceptions_status_detected", table_name="exceptions")
    op.drop_index("ix_exceptions_carrier_detected", table_name="exceptions")
    op.drop_index("ix_exceptions_detected_at", table_name="exceptions")
