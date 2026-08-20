"""add the lesson table

Revision ID: 1b4d5bd6d5d3
Revises: b1c4d7e90a12
Create Date: 2026-08-15 18:53:34.505992

"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "1b4d5bd6d5d3"
down_revision: str | None = "b1c4d7e90a12"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "lesson",
        sa.Column("id", sa.Uuid(), server_default=sa.text("gen_random_uuid()"), nullable=False),
        sa.Column("tutor_id", sa.Uuid(), nullable=False),
        sa.Column("workspace_id", sa.Uuid(), nullable=True),
        sa.Column("title", sa.String(length=255), nullable=True),
        sa.Column("description", sa.Text(), nullable=True),
        sa.Column("meeting_url", sa.Text(), nullable=True),
        sa.Column("scheduled_start", sa.DateTime(timezone=True), nullable=False),
        sa.Column("duration_minutes", sa.Integer(), nullable=False),
        sa.Column("price", sa.Numeric(precision=12, scale=2), nullable=True),
        sa.Column("currency", sa.String(length=3), nullable=True),
        sa.Column(
            "status", sa.String(length=20), server_default=sa.text("'SCHEDULED'"), nullable=False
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
        sa.CheckConstraint("status IN ('SCHEDULED')", name=op.f("chk_lesson_status")),
        sa.CheckConstraint("duration_minutes > 0", name=op.f("chk_lesson_duration_minutes")),
        sa.ForeignKeyConstraint(
            ["tutor_id"], ["user.id"], name=op.f("fk_lesson_tutor_id"), ondelete="CASCADE"
        ),
        sa.ForeignKeyConstraint(
            ["workspace_id"],
            ["workspace.id"],
            name=op.f("fk_lesson_workspace_id"),
            ondelete="SET NULL",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_lesson")),
    )
    op.create_index(
        op.f("idx_lesson_tutor_id_scheduled_start"),
        "lesson",
        ["tutor_id", "scheduled_start"],
        unique=False,
    )
    op.create_index(op.f("idx_lesson_workspace_id"), "lesson", ["workspace_id"], unique=False)


def downgrade() -> None:
    op.drop_index(op.f("idx_lesson_workspace_id"), table_name="lesson")
    op.drop_index(op.f("idx_lesson_tutor_id_scheduled_start"), table_name="lesson")
    op.drop_table("lesson")
