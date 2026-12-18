"""rename user photo_url to avatar_key

Revision ID: d4e8f1a2b3c4
Revises: 0b374b8c314f
Create Date: 2026-12-14 22:20:00.000000

"""

from collections.abc import Sequence

from alembic import op

revision: str = "d4e8f1a2b3c4"
down_revision: str | Sequence[str] | None = "0b374b8c314f"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.alter_column("user", "photo_url", new_column_name="avatar_key")
    op.execute('UPDATE "user" SET avatar_key = NULL')


def downgrade() -> None:
    op.alter_column("user", "avatar_key", new_column_name="photo_url")
