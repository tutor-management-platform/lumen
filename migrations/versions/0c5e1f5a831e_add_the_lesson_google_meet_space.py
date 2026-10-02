"""add the lesson google meet space

Revision ID: 0c5e1f5a831e
Revises: 2914337b3fc0
Create Date: 2026-09-29 18:04:07.084893

"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0c5e1f5a831e"
down_revision: str | None = "2914337b3fc0"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column("lesson", sa.Column("google_meet_space", sa.String(length=255), nullable=True))


def downgrade() -> None:
    op.drop_column("lesson", "google_meet_space")
