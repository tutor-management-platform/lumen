"""add back the user token_version

Revision ID: 327c6756946d
Revises: 330b5f6e8ddf
Create Date: 2026-12-06 20:30:00.000000

"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "327c6756946d"
down_revision: str | None = "330b5f6e8ddf"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column(
        "user",
        sa.Column("token_version", sa.Integer(), server_default=sa.text("0"), nullable=False),
    )


def downgrade() -> None:
    op.drop_column("user", "token_version")
