from datetime import datetime
from decimal import Decimal

from sqlalchemy import CheckConstraint, DateTime, ForeignKey, Index, Numeric, String, Text, text
from sqlalchemy.orm import Mapped, mapped_column

from lumen.core.db.base import Base
from lumen.shared.domain.ids import (
    MaterialId,
    TutorStudentId,
    UserId,
    WorkspaceId,
    WorkspaceMembershipId,
)


class WorkspaceModel(Base):
    __tablename__ = "workspace"
    __table_args__ = (CheckConstraint("status IN ('ACTIVE', 'ARCHIVED')", name="status"),)

    id: Mapped[WorkspaceId] = mapped_column(
        primary_key=True, server_default=text("gen_random_uuid()")
    )
    tutor_id: Mapped[UserId] = mapped_column(ForeignKey("user.id", ondelete="CASCADE"), index=True)
    name: Mapped[str] = mapped_column(String(255))
    description: Mapped[str | None] = mapped_column(Text)
    lesson_price: Mapped[Decimal | None] = mapped_column(Numeric(12, 2))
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
    __table_args__ = (
        Index(
            "uq_workspace_student_workspace_id_tutor_student_id",
            "workspace_id",
            "tutor_student_id",
            unique=True,
            postgresql_where=text("removed_at IS NULL"),
        ),
    )

    id: Mapped[WorkspaceMembershipId] = mapped_column(
        primary_key=True, server_default=text("gen_random_uuid()")
    )
    workspace_id: Mapped[WorkspaceId] = mapped_column(
        ForeignKey("workspace.id", ondelete="CASCADE"), index=True
    )
    tutor_student_id: Mapped[TutorStudentId] = mapped_column(
        ForeignKey("tutor_student.id", ondelete="CASCADE"), index=True
    )
    added_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=text("now()")
    )
    removed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class WorkspaceMaterialModel(Base):
    __tablename__ = "workspace_material"

    workspace_id: Mapped[WorkspaceId] = mapped_column(
        ForeignKey("workspace.id", ondelete="CASCADE"), primary_key=True
    )
    material_id: Mapped[MaterialId] = mapped_column(
        ForeignKey("material.id", ondelete="CASCADE"), primary_key=True, index=True
    )
    attached_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=text("now()")
    )
