"""add the homework submission grade

Revision ID: 330b5f6e8ddf
Revises: 36af7d769581
Create Date: 2026-11-16 00:37:41.749217

"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "330b5f6e8ddf"
down_revision: str | None = "36af7d769581"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column("homework_submission", sa.Column("grade", sa.SmallInteger(), nullable=True))
    op.create_check_constraint(
        op.f("chk_homework_submission_grade"), "homework_submission", "grade BETWEEN 1 AND 10"
    )


def downgrade() -> None:
    op.drop_constraint(op.f("chk_homework_submission_grade"), "homework_submission", type_="check")
    op.drop_column("homework_submission", "grade")
