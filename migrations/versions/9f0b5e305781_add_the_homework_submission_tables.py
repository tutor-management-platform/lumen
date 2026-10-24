"""add the homework submission tables

Revision ID: 9f0b5e305781
Revises: 2229fedb9b3c
Create Date: 2026-10-24 22:01:02.601254

"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "9f0b5e305781"
down_revision: str | None = "2229fedb9b3c"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "homework_submission",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("homework_id", sa.Uuid(), nullable=False),
        sa.Column("workspace_student_id", sa.Uuid(), nullable=False),
        sa.Column("answer", sa.Text(), nullable=True),
        sa.Column("status", sa.String(length=20), nullable=False),
        sa.Column("submitted_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("feedback", sa.Text(), nullable=True),
        sa.Column("feedback_at", sa.DateTime(timezone=True), nullable=True),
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
            "status IN ('DRAFT', 'SUBMITTED_ON_TIME', 'SUBMITTED_LATE', 'REVIEWED')",
            name=op.f("chk_homework_submission_status"),
        ),
        sa.ForeignKeyConstraint(
            ["homework_id"],
            ["homework.id"],
            name=op.f("fk_homework_submission_homework_id"),
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["workspace_student_id"],
            ["workspace_student.id"],
            name=op.f("fk_homework_submission_workspace_student_id"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_homework_submission")),
        sa.UniqueConstraint(
            "homework_id",
            "workspace_student_id",
            name=op.f("uq_homework_submission_homework_id_workspace_student_id"),
        ),
    )
    op.create_index(
        op.f("idx_homework_submission_workspace_student_id"),
        "homework_submission",
        ["workspace_student_id"],
        unique=False,
    )
    op.create_table(
        "homework_submission_attachment",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("submission_id", sa.Uuid(), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column("kind", sa.String(length=10), nullable=False),
        sa.Column("name", sa.String(length=255), nullable=True),
        sa.Column("url", sa.String(length=2048), nullable=True),
        sa.Column("s3_object_key", sa.String(length=512), nullable=True),
        sa.Column("mime_type", sa.String(length=100), nullable=True),
        sa.Column("file_size_bytes", sa.BigInteger(), nullable=True),
        sa.CheckConstraint(
            "(kind = 'FILE' AND name IS NOT NULL AND s3_object_key IS NOT NULL"
            " AND mime_type IS NOT NULL AND file_size_bytes > 0 AND url IS NULL)"
            " OR (kind = 'LINK' AND url IS NOT NULL AND s3_object_key IS NULL"
            " AND mime_type IS NULL AND file_size_bytes IS NULL)",
            name=op.f("chk_homework_submission_attachment_kind_columns"),
        ),
        sa.ForeignKeyConstraint(
            ["submission_id"],
            ["homework_submission.id"],
            name=op.f("fk_homework_submission_attachment_submission_id"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_homework_submission_attachment")),
        sa.UniqueConstraint(
            "s3_object_key", name=op.f("uq_homework_submission_attachment_s3_object_key")
        ),
    )
    op.create_index(
        op.f("idx_homework_submission_attachment_submission_id"),
        "homework_submission_attachment",
        ["submission_id"],
        unique=False,
    )


def downgrade() -> None:
    op.drop_index(
        op.f("idx_homework_submission_attachment_submission_id"),
        table_name="homework_submission_attachment",
    )
    op.drop_table("homework_submission_attachment")
    op.drop_index(
        op.f("idx_homework_submission_workspace_student_id"), table_name="homework_submission"
    )
    op.drop_table("homework_submission")
