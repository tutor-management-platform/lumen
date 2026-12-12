"""add the google calendar sync tables

Revision ID: c4f8a1d2e9b7
Revises: 9d3b6f2a1c84
Create Date: 2026-12-12 12:00:00.000000

"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "c4f8a1d2e9b7"
down_revision: str | Sequence[str] | None = "9d3b6f2a1c84"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "calendar_sync",
        sa.Column("tutor_id", sa.Uuid(), nullable=False),
        sa.Column("calendar_id", sa.String(length=255), nullable=False),
        sa.Column("active", sa.Boolean(), server_default=sa.text("true"), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.ForeignKeyConstraint(
            ["tutor_id"],
            ["user.id"],
            name=op.f("fk_calendar_sync_tutor_id"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("tutor_id", name=op.f("pk_calendar_sync")),
    )
    op.create_table(
        "calendar_event",
        sa.Column("lesson_id", sa.Uuid(), nullable=False),
        sa.Column("calendar_id", sa.String(length=255), nullable=False),
        sa.ForeignKeyConstraint(
            ["lesson_id"],
            ["lesson.id"],
            name=op.f("fk_calendar_event_lesson_id"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("lesson_id", name=op.f("pk_calendar_event")),
    )
    op.drop_column("oauth_connection", "synced_calendar_id")


def downgrade() -> None:
    op.add_column(
        "oauth_connection",
        sa.Column("synced_calendar_id", sa.String(length=255), nullable=True),
    )
    op.drop_table("calendar_event")
    op.drop_table("calendar_sync")
