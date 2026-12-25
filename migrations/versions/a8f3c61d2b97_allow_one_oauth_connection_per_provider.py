"""allow one oauth connection per provider

Revision ID: a8f3c61d2b97
Revises: d4e8f1a2b3c4
Create Date: 2026-12-25 22:30:00.000000

"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "a8f3c61d2b97"
down_revision: str | Sequence[str] | None = "d4e8f1a2b3c4"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    duplicates = (
        "SELECT user_id, provider FROM oauth_connection "
        "GROUP BY user_id, provider HAVING count(*) > 1"
    )
    query = f"SELECT count(DISTINCT user_id) FROM ({duplicates}) AS duplicates"  # noqa: S608
    users = op.get_bind().execute(sa.text(query)).scalar_one()
    if users:
        raise RuntimeError(
            f"Cannot allow one connection per provider, {users} users have more than one "
            "connection to the same provider. For each user and provider this query returns, "
            f"keep one connection, delete the others and run the migration again: {duplicates}"
        )

    op.create_unique_constraint(
        op.f("uq_oauth_connection_user_id_provider"), "oauth_connection", ["user_id", "provider"]
    )


def downgrade() -> None:
    op.drop_constraint(
        op.f("uq_oauth_connection_user_id_provider"), "oauth_connection", type_="unique"
    )
