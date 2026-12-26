"""keep only the absences of a lesson

Revision ID: c7d92e4b1a36
Revises: a8f3c61d2b97
Create Date: 2026-12-26 19:40:00.000000

"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "c7d92e4b1a36"
down_revision: str | Sequence[str] | None = "a8f3c61d2b97"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

CONSTRAINTS = ("pk_{}", "fk_{}_lesson_id", "fk_{}_tutor_student_id")


def rename(old: str, new: str) -> None:
    op.rename_table(old, new)
    for name in CONSTRAINTS:
        op.execute(f"ALTER TABLE {new} RENAME CONSTRAINT {name.format(old)} TO {name.format(new)}")
    op.execute(f"ALTER INDEX idx_{old}_tutor_student_id RENAME TO idx_{new}_tutor_student_id")


def upgrade() -> None:
    op.drop_constraint(op.f("chk_lesson_attendance_status"), "lesson_attendance", type_="check")
    op.drop_column("lesson_attendance", "status")
    rename("lesson_attendance", "lesson_absence")


def downgrade() -> None:
    rename("lesson_absence", "lesson_attendance")
    op.add_column(
        "lesson_attendance",
        sa.Column("status", sa.String(length=20), server_default="ABSENT", nullable=False),
    )
    op.alter_column("lesson_attendance", "status", server_default=None)
    op.create_check_constraint(
        op.f("chk_lesson_attendance_status"), "lesson_attendance", "status IN ('ABSENT')"
    )
