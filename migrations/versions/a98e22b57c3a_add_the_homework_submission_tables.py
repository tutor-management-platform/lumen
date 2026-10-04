"""add the homework submission tables

Revision ID: a98e22b57c3a
Revises: 0c5e1f5a831e
Create Date: 2026-10-04 13:25:17.477884

"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "a98e22b57c3a"
down_revision: str | None = "0c5e1f5a831e"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "homework_submission",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("homework_id", sa.Uuid(), nullable=False),
        sa.Column("student_id", sa.Uuid(), nullable=False),
        sa.Column("answer", sa.Text(), nullable=True),
        sa.Column("submitted_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("late", sa.Boolean(), nullable=False),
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
        sa.ForeignKeyConstraint(
            ["homework_id"],
            ["homework.id"],
            name=op.f("fk_homework_submission_homework_id"),
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["student_id"],
            ["user.id"],
            name=op.f("fk_homework_submission_student_id"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_homework_submission")),
        sa.UniqueConstraint(
            "homework_id", "student_id", name=op.f("uq_homework_submission_homework_id_student_id")
        ),
    )
    op.create_index(
        op.f("idx_homework_submission_student_id"),
        "homework_submission",
        ["student_id"],
        unique=False,
    )
    op.create_table(
        "submission_attachment",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("submission_id", sa.Uuid(), nullable=False),
        sa.Column("file_name", sa.String(length=255), nullable=False),
        sa.Column("mime_type", sa.String(length=100), nullable=False),
        sa.Column("file_size_bytes", sa.BigInteger(), nullable=False),
        sa.Column("s3_object_key", sa.String(length=512), nullable=False),
        sa.CheckConstraint(
            "file_size_bytes > 0", name=op.f("chk_submission_attachment_file_size_bytes")
        ),
        sa.ForeignKeyConstraint(
            ["submission_id"],
            ["homework_submission.id"],
            name=op.f("fk_submission_attachment_submission_id"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_submission_attachment")),
    )
    op.create_index(
        op.f("idx_submission_attachment_submission_id"),
        "submission_attachment",
        ["submission_id"],
        unique=False,
    )


def downgrade() -> None:
    op.drop_index(
        op.f("idx_submission_attachment_submission_id"), table_name="submission_attachment"
    )
    op.drop_table("submission_attachment")
    op.drop_index(op.f("idx_homework_submission_student_id"), table_name="homework_submission")
    op.drop_table("homework_submission")
