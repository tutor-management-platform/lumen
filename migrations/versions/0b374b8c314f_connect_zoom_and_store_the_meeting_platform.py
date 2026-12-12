"""connect zoom and store the meeting platform of a lesson

Revision ID: 0b374b8c314f
Revises: c4f8a1d2e9b7
Create Date: 2026-12-12 01:30:00.000000

"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0b374b8c314f"
down_revision: str | Sequence[str] | None = "c4f8a1d2e9b7"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.drop_constraint(op.f("chk_oauth_connection_provider"), "oauth_connection", type_="check")
    op.create_check_constraint(
        op.f("chk_oauth_connection_provider"), "oauth_connection", "provider IN ('GOOGLE', 'ZOOM')"
    )

    op.alter_column("lesson", "google_meet_space", new_column_name="meeting_id")
    op.add_column("lesson", sa.Column("meeting_platform", sa.String(length=20), nullable=True))
    op.execute("UPDATE lesson SET meeting_platform = 'GOOGLE_MEET' WHERE meeting_id IS NOT NULL")
    op.create_check_constraint(
        op.f("chk_lesson_meeting_platform"),
        "lesson",
        "meeting_platform IN ('GOOGLE_MEET', 'ZOOM')",
    )


def downgrade() -> None:
    op.drop_constraint(op.f("chk_lesson_meeting_platform"), "lesson", type_="check")
    op.execute("UPDATE lesson SET meeting_id = NULL WHERE meeting_platform = 'ZOOM'")
    op.drop_column("lesson", "meeting_platform")
    op.alter_column("lesson", "meeting_id", new_column_name="google_meet_space")

    op.execute("DELETE FROM oauth_connection WHERE provider = 'ZOOM'")
    op.drop_constraint(op.f("chk_oauth_connection_provider"), "oauth_connection", type_="check")
    op.create_check_constraint(
        op.f("chk_oauth_connection_provider"), "oauth_connection", "provider IN ('GOOGLE')"
    )
