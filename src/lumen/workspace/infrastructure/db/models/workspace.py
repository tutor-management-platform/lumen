from datetime import datetime
from decimal import Decimal

from sqlalchemy import (
    CheckConstraint,
    DateTime,
    ForeignKey,
    Numeric,
    String,
    Text,
    UniqueConstraint,
    text,
)
from sqlalchemy.orm import Mapped, mapped_column

from lumen.core.db.base import Base
from lumen.shared.domain.ids import StudentId, TutorId, WorkspaceId, WorkspaceMembershipId


class WorkspaceModel(Base):
    __tablename__ = "workspace"
    __table_args__ = (CheckConstraint("status IN ('ACTIVE', 'ARCHIVED')", name="status"),)

    id: Mapped[WorkspaceId] = mapped_column(
        primary_key=True, server_default=text("gen_random_uuid()")
    )
    tutor_id: Mapped[TutorId] = mapped_column(ForeignKey("user.id", ondelete="CASCADE"), index=True)
    name: Mapped[str] = mapped_column(String(255))
    description: Mapped[str | None] = mapped_column(Text)
    lesson_price: Mapped[Decimal | None] = mapped_column(Numeric(10, 2))
    currency: Mapped[str | None] = mapped_column(String(3))
    status: Mapped[str] = mapped_column(String(20), server_default=text("'ACTIVE'"))
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=text("now()")
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=text("now()")
    )


class WorkspaceMembershipModel(Base):
    __tablename__ = "workspace_student"
    __table_args__ = (UniqueConstraint("workspace_id", "student_id"),)

    id: Mapped[WorkspaceMembershipId] = mapped_column(
        primary_key=True, server_default=text("gen_random_uuid()")
    )
    workspace_id: Mapped[WorkspaceId] = mapped_column(
        ForeignKey("workspace.id", ondelete="CASCADE"), index=True
    )
    student_id: Mapped[StudentId] = mapped_column(
        ForeignKey("user.id", ondelete="CASCADE"), index=True
    )
    joined_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=text("now()")
    )
