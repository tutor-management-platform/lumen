"""add the calendar series event table

Revision ID: a4d19c7e35f8
Revises: f2c6a90b7e13
Create Date: 2026-12-27 18:00:00.000000

"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "a4d19c7e35f8"
down_revision: str | Sequence[str] | None = "f2c6a90b7e13"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "calendar_series_event",
        sa.Column("series_id", sa.Uuid(), nullable=False),
        sa.Column("calendar_id", sa.String(length=255), nullable=False),
        sa.ForeignKeyConstraint(
            ["series_id"],
            ["lesson_series.id"],
            name=op.f("fk_calendar_series_event_series_id"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("series_id", name=op.f("pk_calendar_series_event")),
    )


def downgrade() -> None:
    op.drop_table("calendar_series_event")
