"""drop the user token_version column

Revision ID: b1c4d7e90a12
Revises: e462d0e79531
Create Date: 2026-08-09

"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "b1c4d7e90a12"
down_revision: str | None = "e462d0e79531"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.drop_column("user", "token_version")


def downgrade() -> None:
    op.add_column(
        "user",
        sa.Column("token_version", sa.Integer(), server_default=sa.text("0"), nullable=False),
    )
