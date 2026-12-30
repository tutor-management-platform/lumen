"""index the lessons of a workspace by start

Revision ID: b3e8d27f4c61
Revises: a4d19c7e35f8
Create Date: 2026-12-27 12:00:00.000000

"""

from collections.abc import Sequence

from alembic import op

revision: str = "b3e8d27f4c61"
down_revision: str | Sequence[str] | None = "a4d19c7e35f8"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_index(
        op.f("idx_lesson_workspace_id_scheduled_start"),
        "lesson",
        ["workspace_id", "scheduled_start"],
    )
    op.drop_index(op.f("idx_lesson_workspace_id"), table_name="lesson")


def downgrade() -> None:
    op.create_index(op.f("idx_lesson_workspace_id"), "lesson", ["workspace_id"])
    op.drop_index(op.f("idx_lesson_workspace_id_scheduled_start"), table_name="lesson")
