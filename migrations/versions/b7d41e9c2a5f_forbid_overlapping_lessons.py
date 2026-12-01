"""forbid overlapping lessons of one tutor

Revision ID: b7d41e9c2a5f
Revises: 53184a7c4e71
Create Date: 2026-12-01 19:30:00.000000

"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "b7d41e9c2a5f"
down_revision: str | None = "53184a7c4e71"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

CONSTRAINT = "excl_lesson_tutor_id_period"


def period(alias: str) -> str:
    return (
        f"tsrange(timezone('UTC', {alias}scheduled_start), "
        f"timezone('UTC', {alias}scheduled_start) + {alias}duration_minutes * interval '1 minute')"
    )


def upgrade() -> None:
    op.execute("CREATE EXTENSION IF NOT EXISTS btree_gist")

    query = (
        "SELECT a.id, b.id FROM lesson a JOIN lesson b "  # noqa: S608
        "ON a.tutor_id = b.tutor_id AND a.id < b.id "
        "WHERE a.status <> 'CANCELLED' AND b.status <> 'CANCELLED' "
        f"AND {period('a.')} && {period('b.')} "
        "ORDER BY a.scheduled_start"
    )
    overlaps = op.get_bind().execute(sa.text(query)).all()
    if overlaps:
        pairs = "\n".join(f"  {first} overlaps {second}" for first, second in overlaps)
        raise RuntimeError(
            f"Cannot forbid overlapping lessons, {len(overlaps)} pairs already overlap. "
            f"Move or cancel one lesson of each pair and run the migration again:\n{pairs}"
        )

    op.create_exclude_constraint(
        CONSTRAINT,
        "lesson",
        ("tutor_id", "="),
        (sa.text(period("")), "&&"),
        where=sa.text("status <> 'CANCELLED'"),
        using="gist",
    )


def downgrade() -> None:
    op.drop_constraint(CONSTRAINT, "lesson")
