"""add the lesson series table

Revision ID: f2c6a90b7e13
Revises: c7d92e4b1a36
Create Date: 2026-12-27 12:00:00.000000

"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "f2c6a90b7e13"
down_revision: str | Sequence[str] | None = "c7d92e4b1a36"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "lesson_series",
        sa.Column("id", sa.Uuid(), server_default=sa.text("gen_random_uuid()"), nullable=False),
        sa.Column("tutor_id", sa.Uuid(), nullable=False),
        sa.Column("workspace_id", sa.Uuid(), nullable=True),
        sa.Column("title", sa.String(length=255), nullable=True),
        sa.Column("description", sa.Text(), nullable=True),
        sa.Column("meeting_url", sa.Text(), nullable=True),
        sa.Column("rrule", sa.Text(), nullable=False),
        sa.Column("dtstart", sa.DateTime(timezone=True), nullable=False),
        sa.Column("timezone", sa.String(length=50), nullable=False),
        sa.Column("duration_minutes", sa.Integer(), nullable=False),
        sa.Column("price", sa.Numeric(precision=12, scale=2), nullable=True),
        sa.Column("currency", sa.String(length=3), nullable=True),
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
        sa.CheckConstraint("duration_minutes > 0", name=op.f("chk_lesson_series_duration_minutes")),
        sa.ForeignKeyConstraint(
            ["tutor_id"], ["user.id"], name=op.f("fk_lesson_series_tutor_id"), ondelete="CASCADE"
        ),
        sa.ForeignKeyConstraint(
            ["workspace_id"],
            ["workspace.id"],
            name=op.f("fk_lesson_series_workspace_id"),
            ondelete="SET NULL",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_lesson_series")),
    )
    op.create_index(op.f("idx_lesson_series_tutor_id"), "lesson_series", ["tutor_id"], unique=False)
    op.create_index(
        op.f("idx_lesson_series_workspace_id"), "lesson_series", ["workspace_id"], unique=False
    )
    op.add_column("lesson", sa.Column("series_id", sa.Uuid(), nullable=True))
    op.add_column(
        "lesson",
        sa.Column(
            "is_series_exception", sa.Boolean(), server_default=sa.text("false"), nullable=False
        ),
    )
    op.create_foreign_key(
        op.f("fk_lesson_series_id"),
        "lesson",
        "lesson_series",
        ["series_id"],
        ["id"],
        ondelete="SET NULL",
    )
    op.create_index(op.f("idx_lesson_series_id"), "lesson", ["series_id"], unique=False)


def downgrade() -> None:
    op.drop_index(op.f("idx_lesson_series_id"), table_name="lesson")
    op.drop_constraint(op.f("fk_lesson_series_id"), "lesson", type_="foreignkey")
    op.drop_column("lesson", "is_series_exception")
    op.drop_column("lesson", "series_id")
    op.drop_index(op.f("idx_lesson_series_workspace_id"), table_name="lesson_series")
    op.drop_index(op.f("idx_lesson_series_tutor_id"), table_name="lesson_series")
    op.drop_table("lesson_series")
