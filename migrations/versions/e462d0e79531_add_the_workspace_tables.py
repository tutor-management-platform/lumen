"""add the workspace tables

Revision ID: e462d0e79531
Revises: 27ad5662b37b
Create Date: 2026-08-05 23:23:36.041388

"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "e462d0e79531"
down_revision: str | None = "27ad5662b37b"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "workspace",
        sa.Column("id", sa.Uuid(), server_default=sa.text("gen_random_uuid()"), nullable=False),
        sa.Column("tutor_id", sa.Uuid(), nullable=False),
        sa.Column("name", sa.String(length=255), nullable=False),
        sa.Column("description", sa.Text(), nullable=True),
        sa.Column("lesson_price", sa.Numeric(precision=12, scale=2), nullable=True),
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
        sa.CheckConstraint("status IN ('ACTIVE', 'ARCHIVED')", name=op.f("chk_workspace_status")),
        sa.ForeignKeyConstraint(
            ["tutor_id"], ["user.id"], name=op.f("fk_workspace_tutor_id"), ondelete="CASCADE"
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_workspace")),
    )
    op.create_index(op.f("idx_workspace_tutor_id"), "workspace", ["tutor_id"], unique=False)
    op.create_table(
        "workspace_student",
        sa.Column("id", sa.Uuid(), server_default=sa.text("gen_random_uuid()"), nullable=False),
        sa.Column("workspace_id", sa.Uuid(), nullable=False),
        sa.Column("tutor_student_id", sa.Uuid(), nullable=False),
        sa.Column(
            "added_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False
        ),
        sa.ForeignKeyConstraint(
            ["tutor_student_id"],
            ["tutor_student.id"],
            name=op.f("fk_workspace_student_tutor_student_id"),
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["workspace_id"],
            ["workspace.id"],
            name=op.f("fk_workspace_student_workspace_id"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_workspace_student")),
        sa.UniqueConstraint(
            "workspace_id",
            "tutor_student_id",
            name=op.f("uq_workspace_student_workspace_id_tutor_student_id"),
        ),
    )
    op.create_index(
        op.f("idx_workspace_student_tutor_student_id"),
        "workspace_student",
        ["tutor_student_id"],
        unique=False,
    )
    op.create_index(
        op.f("idx_workspace_student_workspace_id"),
        "workspace_student",
        ["workspace_id"],
        unique=False,
    )


def downgrade() -> None:
    op.drop_index(op.f("idx_workspace_student_workspace_id"), table_name="workspace_student")
    op.drop_index(op.f("idx_workspace_student_tutor_student_id"), table_name="workspace_student")
    op.drop_table("workspace_student")
    op.drop_index(op.f("idx_workspace_tutor_id"), table_name="workspace")
    op.drop_table("workspace")
