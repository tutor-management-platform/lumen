"""add the student invitation table

Revision ID: e7a2c4b91d05
Revises: 53184a7c4e71
Create Date: 2026-12-04 22:30:00.000000

"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "e7a2c4b91d05"
down_revision: str | None = "53184a7c4e71"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "student_invitation",
        sa.Column("id", sa.Uuid(), server_default=sa.text("gen_random_uuid()"), nullable=False),
        sa.Column("tutor_id", sa.Uuid(), nullable=False),
        sa.Column("email", sa.String(length=255), nullable=False),
        sa.Column("token_hash", sa.String(length=64), nullable=False),
        sa.Column(
            "status", sa.String(length=20), server_default=sa.text("'PENDING'"), nullable=False
        ),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("last_sent_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("send_failed_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("responded_at", sa.DateTime(timezone=True), nullable=True),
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
        sa.CheckConstraint(
            "status IN ('PENDING', 'ACCEPTED', 'DECLINED', 'REVOKED')",
            name=op.f("chk_student_invitation_status"),
        ),
        sa.ForeignKeyConstraint(
            ["tutor_id"],
            ["user.id"],
            name=op.f("fk_student_invitation_tutor_id"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_student_invitation")),
        sa.UniqueConstraint("token_hash", name=op.f("uq_student_invitation_token_hash")),
    )
    op.create_index(
        op.f("idx_student_invitation_tutor_id"), "student_invitation", ["tutor_id"], unique=False
    )
    op.create_index(
        op.f("idx_student_invitation_email"), "student_invitation", ["email"], unique=False
    )
    op.create_index(
        "uq_student_invitation_tutor_id_email_pending",
        "student_invitation",
        ["tutor_id", "email"],
        unique=True,
        postgresql_where=sa.text("status = 'PENDING'"),
    )


def downgrade() -> None:
    op.drop_index(
        "uq_student_invitation_tutor_id_email_pending",
        table_name="student_invitation",
        postgresql_where=sa.text("status = 'PENDING'"),
    )
    op.drop_index(op.f("idx_student_invitation_email"), table_name="student_invitation")
    op.drop_index(op.f("idx_student_invitation_tutor_id"), table_name="student_invitation")
    op.drop_table("student_invitation")
