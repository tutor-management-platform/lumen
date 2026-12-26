"""add a version to the rows that requests update

Revision ID: c7e4b92f6a18
Revises: a8f3c61d2b97
Create Date: 2026-12-25 23:55:00.000000

"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "c7e4b92f6a18"
down_revision: str | Sequence[str] | None = "a8f3c61d2b97"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

TABLES = (
    "user",
    "tutor_profile",
    "tutor_student",
    "student_invitation",
    "workspace",
    "workspace_student",
    "homework",
    "lesson",
    "material_category",
    "material",
)


def upgrade() -> None:
    for table in TABLES:
        op.add_column(
            table, sa.Column("version", sa.Integer(), server_default=sa.text("1"), nullable=False)
        )


def downgrade() -> None:
    for table in reversed(TABLES):
        op.drop_column(table, "version")
