"""make the user email unique regardless of case

Revision ID: 272ccac7f441
Revises: 2229fedb9b3c
Create Date: 2026-11-01 23:39:47.045742

"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "272ccac7f441"
down_revision: str | None = "2229fedb9b3c"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_index("uq_user_lower_email", "user", [sa.text("lower(email)")], unique=True)
    op.execute('UPDATE "user" SET email = lower(email) WHERE email <> lower(email)')
    op.drop_constraint(op.f("uq_user_email"), "user", type_="unique")


def downgrade() -> None:
    op.create_unique_constraint(op.f("uq_user_email"), "user", ["email"])
    op.drop_index("uq_user_lower_email", table_name="user")
