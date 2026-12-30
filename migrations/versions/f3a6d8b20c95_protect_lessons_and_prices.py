"""protect lessons and prices

Revision ID: f3a6d8b20c95
Revises: e5b1c93d7a42
Create Date: 2026-12-30 23:30:00.000000

"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "f3a6d8b20c95"
down_revision: str | Sequence[str] | None = "e5b1c93d7a42"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

PRICES = (
    ("workspace", "lesson_price"),
    ("lesson", "price"),
    ("lesson_series", "price"),
    ("tutor_student", "custom_lesson_price"),
)


def upgrade() -> None:
    connection = op.get_bind()
    broken = [
        f"  {table} {row_id}"
        for table, price in PRICES
        for row_id in connection.scalars(
            sa.text(
                f"SELECT id FROM {table} "  # noqa: S608
                f"WHERE num_nulls({price}, currency) = 1 OR {price} < 0 ORDER BY id"
            )
        )
    ]
    profiles = connection.scalar(
        sa.text("SELECT count(*) FROM tutor_profile WHERE default_lesson_price < 0")
    )
    if profiles:
        broken.append(f"  tutor_profile WHERE default_lesson_price < 0, {profiles} rows")
    if broken:
        rows = "\n".join(broken)
        raise RuntimeError(
            "Cannot protect prices, these rows have a negative price, a price without a currency "
            f"or a currency without a price. Correct them and run the migration again:\n{rows}"
        )

    for table, price in PRICES:
        op.create_check_constraint(
            op.f(f"chk_{table}_{price}"),
            table,
            f"num_nulls({price}, currency) IN (0, 2) AND {price} >= 0",
        )
    op.create_check_constraint(
        op.f("chk_tutor_profile_default_lesson_price"),
        "tutor_profile",
        "default_lesson_price >= 0",
    )
    op.drop_constraint(op.f("fk_lesson_workspace_id"), "lesson", type_="foreignkey")
    op.create_foreign_key(
        op.f("fk_lesson_workspace_id"), "lesson", "workspace", ["workspace_id"], ["id"]
    )


def downgrade() -> None:
    op.drop_constraint(op.f("fk_lesson_workspace_id"), "lesson", type_="foreignkey")
    op.create_foreign_key(
        op.f("fk_lesson_workspace_id"),
        "lesson",
        "workspace",
        ["workspace_id"],
        ["id"],
        ondelete="SET NULL",
    )
    op.drop_constraint(
        op.f("chk_tutor_profile_default_lesson_price"), "tutor_profile", type_="check"
    )
    for table, price in PRICES:
        op.drop_constraint(op.f(f"chk_{table}_{price}"), table, type_="check")
