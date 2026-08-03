"""add the oauth connection table

Revision ID: 723caa3363a0
Revises: 6f87db5058ca
Create Date: 2026-08-03 20:48:55.933185

"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "723caa3363a0"
down_revision: str | None = "6f87db5058ca"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "oauth_connection",
        sa.Column("id", sa.Uuid(), server_default=sa.text("gen_random_uuid()"), nullable=False),
        sa.Column("user_id", sa.Uuid(), nullable=False),
        sa.Column("provider", sa.String(length=20), nullable=False),
        sa.Column("provider_user_id", sa.String(length=255), nullable=False),
        sa.Column("provider_account_email", sa.String(length=255), nullable=True),
        sa.Column("access_token_encrypted", sa.Text(), nullable=True),
        sa.Column("refresh_token_encrypted", sa.Text(), nullable=True),
        sa.Column("token_expires_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("scope", sa.String(length=512), nullable=True),
        sa.Column("synced_calendar_id", sa.String(length=255), nullable=True),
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
        sa.CheckConstraint("provider IN ('GOOGLE')", name=op.f("chk_oauth_connection_provider")),
        sa.ForeignKeyConstraint(
            ["user_id"],
            ["user.id"],
            name=op.f("fk_oauth_connection_user_id"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_oauth_connection")),
        sa.UniqueConstraint(
            "provider",
            "provider_user_id",
            name=op.f("uq_oauth_connection_provider_provider_user_id"),
        ),
    )
    op.create_index(
        op.f("idx_oauth_connection_user_id"), "oauth_connection", ["user_id"], unique=False
    )


def downgrade() -> None:
    op.drop_index(op.f("idx_oauth_connection_user_id"), table_name="oauth_connection")
    op.drop_table("oauth_connection")
