"""add the workspace material table

Revision ID: 2914337b3fc0
Revises: 8933174e5d1e
Create Date: 2026-09-27 17:54:43.018853

"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "2914337b3fc0"
down_revision: str | None = "8933174e5d1e"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "workspace_material",
        sa.Column("workspace_id", sa.Uuid(), nullable=False),
        sa.Column("material_id", sa.Uuid(), nullable=False),
        sa.Column(
            "attached_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.ForeignKeyConstraint(
            ["material_id"],
            ["material.id"],
            name=op.f("fk_workspace_material_material_id"),
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["workspace_id"],
            ["workspace.id"],
            name=op.f("fk_workspace_material_workspace_id"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("workspace_id", "material_id", name=op.f("pk_workspace_material")),
    )
    op.create_index(
        op.f("idx_workspace_material_material_id"),
        "workspace_material",
        ["material_id"],
        unique=False,
    )


def downgrade() -> None:
    op.drop_index(op.f("idx_workspace_material_material_id"), table_name="workspace_material")
    op.drop_table("workspace_material")
