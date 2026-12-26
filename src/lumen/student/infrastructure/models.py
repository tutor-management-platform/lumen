from datetime import datetime
from decimal import Decimal

from sqlalchemy import (
    CheckConstraint,
    DateTime,
    ForeignKey,
    Index,
    Numeric,
    String,
    Text,
    UniqueConstraint,
    text,
)
from sqlalchemy.orm import Mapped, mapped_column

from lumen.core.db.base import Base
from lumen.core.db.versioning import VersionColumn
from lumen.shared.domain.ids import StudentInvitationId, TutorStudentId, UserId


class TutorStudentModel(VersionColumn, Base):
    __tablename__ = "tutor_student"
    __table_args__ = (
        UniqueConstraint("tutor_id", "student_id"),
        CheckConstraint("status IN ('ACTIVE', 'ARCHIVED')", name="status"),
    )

    id: Mapped[TutorStudentId] = mapped_column(
        primary_key=True, server_default=text("gen_random_uuid()")
    )
    tutor_id: Mapped[UserId] = mapped_column(ForeignKey("user.id", ondelete="CASCADE"), index=True)
    student_id: Mapped[UserId] = mapped_column(
        ForeignKey("user.id", ondelete="CASCADE"), index=True
    )
    notes: Mapped[str | None] = mapped_column(Text)
    custom_lesson_price: Mapped[Decimal | None] = mapped_column(Numeric(12, 2))
    currency: Mapped[str | None] = mapped_column(String(3))
    status: Mapped[str] = mapped_column(String(20), server_default=text("'ACTIVE'"))
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=text("now()")
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=text("now()")
    )


class StudentInvitationModel(VersionColumn, Base):
    __tablename__ = "student_invitation"
    __table_args__ = (
        CheckConstraint("status IN ('PENDING', 'ACCEPTED', 'DECLINED', 'REVOKED')", name="status"),
        Index(
            "uq_student_invitation_tutor_id_email_pending",
            "tutor_id",
            "email",
            unique=True,
            postgresql_where=text("status = 'PENDING'"),
        ),
    )

    id: Mapped[StudentInvitationId] = mapped_column(
        primary_key=True, server_default=text("gen_random_uuid()")
    )
    tutor_id: Mapped[UserId] = mapped_column(ForeignKey("user.id", ondelete="CASCADE"), index=True)
    email: Mapped[str] = mapped_column(String(255))
    token_hash: Mapped[str] = mapped_column(String(64), unique=True)
    status: Mapped[str] = mapped_column(String(20), server_default=text("'PENDING'"))
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    last_sent_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    send_failed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    responded_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=text("now()")
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=text("now()")
    )
