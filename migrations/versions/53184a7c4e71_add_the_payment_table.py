"""add the payment table

Revision ID: 53184a7c4e71
Revises: 36af7d769581
Create Date: 2026-11-15 15:34:25.841863

"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "53184a7c4e71"
down_revision: str | None = "36af7d769581"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "payment",
        sa.Column("id", sa.Uuid(), server_default=sa.text("gen_random_uuid()"), nullable=False),
        sa.Column("tutor_id", sa.Uuid(), nullable=False),
        sa.Column("tutor_student_id", sa.Uuid(), nullable=False),
        sa.Column("amount", sa.Numeric(precision=12, scale=2), nullable=False),
        sa.Column("currency", sa.String(length=3), nullable=False),
        sa.Column("method", sa.String(length=20), nullable=False),
        sa.Column("paid_on", sa.Date(), nullable=False),
        sa.Column("note", sa.Text(), nullable=True),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.CheckConstraint(
            "method IN ('CASH', 'CARD', 'BANK_TRANSFER')", name=op.f("chk_payment_method")
        ),
        sa.CheckConstraint("amount > 0", name=op.f("chk_payment_amount")),
        sa.ForeignKeyConstraint(
            ["tutor_id"], ["user.id"], name=op.f("fk_payment_tutor_id"), ondelete="CASCADE"
        ),
        sa.ForeignKeyConstraint(
            ["tutor_student_id"],
            ["tutor_student.id"],
            name=op.f("fk_payment_tutor_student_id"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_payment")),
    )
    op.create_index(
        op.f("idx_payment_tutor_id_paid_on"), "payment", ["tutor_id", "paid_on"], unique=False
    )
    op.create_index(
        op.f("idx_payment_tutor_student_id"), "payment", ["tutor_student_id"], unique=False
    )


def downgrade() -> None:
    op.drop_index(op.f("idx_payment_tutor_student_id"), table_name="payment")
    op.drop_index(op.f("idx_payment_tutor_id_paid_on"), table_name="payment")
    op.drop_table("payment")
