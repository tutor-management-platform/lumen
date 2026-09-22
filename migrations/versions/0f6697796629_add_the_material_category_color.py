"""add the material category color

Revision ID: 0f6697796629
Revises: c3a91f52d47b
Create Date: 2026-09-10 22:54:58.829796

"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0f6697796629"
down_revision: str | None = "c3a91f52d47b"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

COLORS = ("SLATE", "RED", "AMBER", "GREEN", "TEAL", "BLUE", "VIOLET", "PINK")


def upgrade() -> None:
    op.add_column(
        "material_category",
        sa.Column("color", sa.String(length=20), server_default=sa.text("'SLATE'"), nullable=False),
    )
    op.create_check_constraint(
        "color",
        "material_category",
        "color IN ({})".format(", ".join(f"'{color}'" for color in COLORS)),
    )


def downgrade() -> None:
    op.drop_constraint(op.f("chk_material_category_color"), "material_category", type_="check")
    op.drop_column("material_category", "color")
