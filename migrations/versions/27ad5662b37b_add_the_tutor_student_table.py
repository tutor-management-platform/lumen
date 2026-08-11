"""add the tutor student table

Revision ID: 27ad5662b37b
Revises: 723caa3363a0
Create Date: 2026-08-05 23:07:32.445755

"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "27ad5662b37b"
down_revision: str | None = "723caa3363a0"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "tutor_student",
        sa.Column("id", sa.Uuid(), server_default=sa.text("gen_random_uuid()"), nullable=False),
        sa.Column("tutor_id", sa.Uuid(), nullable=False),
        sa.Column("student_id", sa.Uuid(), nullable=False),
        sa.Column("notes", sa.Text(), nullable=True),
        sa.Column("custom_lesson_price", sa.Numeric(precision=12, scale=2), nullable=True),
        sa.Column("currency", sa.String(length=3), nullable=True),
        sa.Column(
            "status", sa.String(length=20), server_default=sa.text("'ACTIVE'"), nullable=False
        ),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.CheckConstraint(
            "status IN ('ACTIVE', 'ARCHIVED')", name=op.f("chk_tutor_student_status")
        ),
        sa.ForeignKeyConstraint(
            ["student_id"],
            ["user.id"],
            name=op.f("fk_tutor_student_student_id"),
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["tutor_id"], ["user.id"], name=op.f("fk_tutor_student_tutor_id"), ondelete="CASCADE"
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_tutor_student")),
        sa.UniqueConstraint(
            "tutor_id", "student_id", name=op.f("uq_tutor_student_tutor_id_student_id")
        ),
    )
    op.create_index(
        op.f("idx_tutor_student_student_id"), "tutor_student", ["student_id"], unique=False
    )
    op.create_index(op.f("idx_tutor_student_tutor_id"), "tutor_student", ["tutor_id"], unique=False)


def downgrade() -> None:
    op.drop_index(op.f("idx_tutor_student_tutor_id"), table_name="tutor_student")
    op.drop_index(op.f("idx_tutor_student_student_id"), table_name="tutor_student")
    op.drop_table("tutor_student")
