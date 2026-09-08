"""add the material tables

Revision ID: c3a91f52d47b
Revises: 1b4d5bd6d5d3
Create Date: 2026-08-26 21:10:12.884301

"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "c3a91f52d47b"
down_revision: str | None = "1b4d5bd6d5d3"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "material_category",
        sa.Column("id", sa.Uuid(), server_default=sa.text("gen_random_uuid()"), nullable=False),
        sa.Column("tutor_id", sa.Uuid(), nullable=False),
        sa.Column("name", sa.String(length=100), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.ForeignKeyConstraint(
            ["tutor_id"],
            ["user.id"],
            name=op.f("fk_material_category_tutor_id"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_material_category")),
        sa.UniqueConstraint("tutor_id", "id", name=op.f("uq_material_category_tutor_id_id")),
    )
    op.create_index(
        "uq_material_category_tutor_id_lower_name",
        "material_category",
        ["tutor_id", sa.text("lower(name)")],
        unique=True,
    )
    op.create_table(
        "material",
        sa.Column("id", sa.Uuid(), server_default=sa.text("gen_random_uuid()"), nullable=False),
        sa.Column("tutor_id", sa.Uuid(), nullable=False),
        sa.Column("title", sa.String(length=255), nullable=False),
        sa.Column("description", sa.Text(), nullable=True),
        sa.Column("file_name", sa.String(length=255), nullable=False),
        sa.Column("mime_type", sa.String(length=100), nullable=False),
        sa.Column("file_size_bytes", sa.BigInteger(), nullable=False),
        sa.Column("s3_object_key", sa.String(length=512), nullable=False),
        sa.Column("category_id", sa.Uuid(), nullable=True),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.CheckConstraint("file_size_bytes > 0", name=op.f("chk_material_file_size_bytes")),
        sa.ForeignKeyConstraint(
            ["tutor_id"], ["user.id"], name=op.f("fk_material_tutor_id"), ondelete="CASCADE"
        ),
        sa.ForeignKeyConstraint(
            ["tutor_id", "category_id"],
            ["material_category.tutor_id", "material_category.id"],
            name="fk_material_tutor_id_category_id",
            ondelete="SET NULL (category_id)",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_material")),
    )
    op.create_index(op.f("idx_material_tutor_id"), "material", ["tutor_id"], unique=False)


def downgrade() -> None:
    op.drop_index(op.f("idx_material_tutor_id"), table_name="material")
    op.drop_table("material")
    op.drop_index("uq_material_category_tutor_id_lower_name", table_name="material_category")
    op.drop_table("material_category")
