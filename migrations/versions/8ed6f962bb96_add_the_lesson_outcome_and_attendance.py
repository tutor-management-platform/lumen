"""add the lesson outcome and attendance

Revision ID: 8ed6f962bb96
Revises: 272ccac7f441
Create Date: 2026-11-07 12:00:00.000000

"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "8ed6f962bb96"
down_revision: str | None = "272ccac7f441"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column(
        "lesson",
        sa.Column("chargeable", sa.Boolean(), server_default=sa.text("false"), nullable=False),
    )
    op.drop_constraint(op.f("chk_lesson_status"), "lesson", type_="check")
    op.create_check_constraint(
        op.f("chk_lesson_status"), "lesson", "status IN ('SCHEDULED', 'COMPLETED', 'CANCELLED')"
    )
    op.create_table(
        "lesson_attendance",
        sa.Column("lesson_id", sa.Uuid(), nullable=False),
        sa.Column("tutor_student_id", sa.Uuid(), nullable=False),
        sa.Column("status", sa.String(length=20), nullable=False),
        sa.Column("chargeable", sa.Boolean(), nullable=False),
        sa.Column("notified", sa.Boolean(), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.CheckConstraint("status IN ('ABSENT')", name=op.f("chk_lesson_attendance_status")),
        sa.ForeignKeyConstraint(
            ["lesson_id"],
            ["lesson.id"],
            name=op.f("fk_lesson_attendance_lesson_id"),
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["tutor_student_id"],
            ["tutor_student.id"],
            name=op.f("fk_lesson_attendance_tutor_student_id"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("lesson_id", "tutor_student_id", name=op.f("pk_lesson_attendance")),
    )
    op.create_index(
        op.f("idx_lesson_attendance_tutor_student_id"),
        "lesson_attendance",
        ["tutor_student_id"],
        unique=False,
    )


def downgrade() -> None:
    op.drop_index(op.f("idx_lesson_attendance_tutor_student_id"), table_name="lesson_attendance")
    op.drop_table("lesson_attendance")
    op.drop_constraint(op.f("chk_lesson_status"), "lesson", type_="check")
    op.execute("UPDATE lesson SET status = 'SCHEDULED' WHERE status <> 'SCHEDULED'")
    op.create_check_constraint(op.f("chk_lesson_status"), "lesson", "status IN ('SCHEDULED')")
    op.drop_column("lesson", "chargeable")
