"""drop the meeting platform and id of a lesson

Revision ID: e5b1c93d7a42
Revises: a4d19c7e35f8
Create Date: 2026-12-30 20:00:00.000000

"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "e5b1c93d7a42"
down_revision: str | Sequence[str] | None = "a4d19c7e35f8"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.drop_constraint(op.f("chk_lesson_meeting_platform"), "lesson", type_="check")
    op.drop_column("lesson", "meeting_platform")
    op.drop_column("lesson", "meeting_id")


def downgrade() -> None:
    op.add_column("lesson", sa.Column("meeting_id", sa.String(length=255), nullable=True))
    op.add_column("lesson", sa.Column("meeting_platform", sa.String(length=20), nullable=True))
    op.create_check_constraint(
        op.f("chk_lesson_meeting_platform"),
        "lesson",
        "meeting_platform IN ('GOOGLE_MEET', 'ZOOM')",
    )
