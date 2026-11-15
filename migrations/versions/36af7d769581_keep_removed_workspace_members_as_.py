"""keep removed workspace members as history

Revision ID: 36af7d769581
Revises: 8ed6f962bb96, 9f0b5e305781
Create Date: 2026-11-08 15:12:48.518559

"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "36af7d769581"
down_revision: str | Sequence[str] | None = ("8ed6f962bb96", "9f0b5e305781")
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column(
        "workspace_student", sa.Column("removed_at", sa.DateTime(timezone=True), nullable=True)
    )
    op.drop_constraint(
        op.f("uq_workspace_student_workspace_id_tutor_student_id"),
        "workspace_student",
        type_="unique",
    )
    op.create_index(
        "uq_workspace_student_workspace_id_tutor_student_id",
        "workspace_student",
        ["workspace_id", "tutor_student_id"],
        unique=True,
        postgresql_where=sa.text("removed_at IS NULL"),
    )


def downgrade() -> None:
    op.execute("DELETE FROM workspace_student WHERE removed_at IS NOT NULL")
    op.drop_index(
        "uq_workspace_student_workspace_id_tutor_student_id", table_name="workspace_student"
    )
    op.create_unique_constraint(
        op.f("uq_workspace_student_workspace_id_tutor_student_id"),
        "workspace_student",
        ["workspace_id", "tutor_student_id"],
    )
    op.drop_column("workspace_student", "removed_at")
