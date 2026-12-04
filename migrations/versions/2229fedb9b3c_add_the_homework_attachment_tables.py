"""add the homework attachment tables

Revision ID: 2229fedb9b3c
Revises: 0c5e1f5a831e
Create Date: 2026-10-07 22:01:31.474139

"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "2229fedb9b3c"
down_revision: str | None = "0c5e1f5a831e"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "homework_attachment",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("homework_id", sa.Uuid(), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column("kind", sa.String(length=10), nullable=False),
        sa.Column("name", sa.String(length=255), nullable=True),
        sa.Column("url", sa.String(length=2048), nullable=True),
        sa.Column("s3_object_key", sa.String(length=512), nullable=True),
        sa.Column("mime_type", sa.String(length=100), nullable=True),
        sa.Column("file_size_bytes", sa.BigInteger(), nullable=True),
        sa.CheckConstraint(
            "(kind = 'FILE' AND name IS NOT NULL AND s3_object_key IS NOT NULL"
            " AND mime_type IS NOT NULL AND file_size_bytes > 0 AND url IS NULL)"
            " OR (kind = 'LINK' AND url IS NOT NULL AND s3_object_key IS NULL"
            " AND mime_type IS NULL AND file_size_bytes IS NULL)",
            name=op.f("chk_homework_attachment_kind_columns"),
        ),
        sa.ForeignKeyConstraint(
            ["homework_id"],
            ["homework.id"],
            name=op.f("fk_homework_attachment_homework_id"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_homework_attachment")),
        sa.UniqueConstraint("s3_object_key", name=op.f("uq_homework_attachment_s3_object_key")),
    )
    op.create_index(
        op.f("idx_homework_attachment_homework_id"),
        "homework_attachment",
        ["homework_id"],
        unique=False,
    )
    op.create_table(
        "homework_material",
        sa.Column("homework_id", sa.Uuid(), nullable=False),
        sa.Column("material_id", sa.Uuid(), nullable=False),
        sa.Column(
            "attached_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.ForeignKeyConstraint(
            ["homework_id"],
            ["homework.id"],
            name=op.f("fk_homework_material_homework_id"),
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["material_id"],
            ["material.id"],
            name=op.f("fk_homework_material_material_id"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("homework_id", "material_id", name=op.f("pk_homework_material")),
    )
    op.create_index(
        op.f("idx_homework_material_material_id"),
        "homework_material",
        ["material_id"],
        unique=False,
    )


def downgrade() -> None:
    op.drop_index(op.f("idx_homework_material_material_id"), table_name="homework_material")
    op.drop_table("homework_material")
    op.drop_index(op.f("idx_homework_attachment_homework_id"), table_name="homework_attachment")
    op.drop_table("homework_attachment")
