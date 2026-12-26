from datetime import datetime
from decimal import Decimal

from sqlalchemy import (
    BigInteger,
    CheckConstraint,
    DateTime,
    ForeignKey,
    Index,
    Numeric,
    SmallInteger,
    String,
    Text,
    UniqueConstraint,
    text,
)
from sqlalchemy.orm import Mapped, mapped_column

from lumen.core.db.base import Base
from lumen.core.db.versioning import VersionColumn
from lumen.shared.domain.ids import (
    HomeworkAttachmentId,
    HomeworkId,
    HomeworkSubmissionId,
    MaterialId,
    SubmissionAttachmentId,
    TutorStudentId,
    UserId,
    WorkspaceId,
    WorkspaceMembershipId,
)
from lumen.workspace.domain.attachment import MAX_URL_LENGTH
from lumen.workspace.domain.submission import MAX_GRADE, MIN_GRADE


class WorkspaceModel(VersionColumn, Base):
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


class WorkspaceMembershipModel(VersionColumn, Base):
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


class AttachmentColumns:
    kind: Mapped[str] = mapped_column(String(10))
    name: Mapped[str | None] = mapped_column(String(255))
    url: Mapped[str | None] = mapped_column(String(MAX_URL_LENGTH))
    s3_object_key: Mapped[str | None] = mapped_column(String(512), unique=True)
    mime_type: Mapped[str | None] = mapped_column(String(100))
    file_size_bytes: Mapped[int | None] = mapped_column(BigInteger)


def attachment_kind_check() -> CheckConstraint:
    return CheckConstraint(
        "(kind = 'FILE' AND name IS NOT NULL AND s3_object_key IS NOT NULL"
        " AND mime_type IS NOT NULL AND file_size_bytes > 0 AND url IS NULL)"
        " OR (kind = 'LINK' AND url IS NOT NULL AND s3_object_key IS NULL"
        " AND mime_type IS NULL AND file_size_bytes IS NULL)",
        name="kind_columns",
    )


class HomeworkModel(VersionColumn, Base):
    __tablename__ = "homework"
    __table_args__ = (
        CheckConstraint("status IN ('TODO', 'IN_PROGRESS', 'COMPLETED')", name="status"),
    )

    id: Mapped[HomeworkId] = mapped_column(
        primary_key=True, server_default=text("gen_random_uuid()")
    )
    workspace_id: Mapped[WorkspaceId] = mapped_column(
        ForeignKey("workspace.id", ondelete="CASCADE"), index=True
    )
    title: Mapped[str] = mapped_column(String(255))
    description: Mapped[str] = mapped_column(Text)
    due_date: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    status: Mapped[str] = mapped_column(String(20), server_default=text("'TODO'"))
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=text("now()")
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=text("now()")
    )


class HomeworkAttachmentModel(AttachmentColumns, Base):
    __tablename__ = "homework_attachment"
    __table_args__ = (attachment_kind_check(),)

    id: Mapped[HomeworkAttachmentId] = mapped_column(primary_key=True)
    homework_id: Mapped[HomeworkId] = mapped_column(
        ForeignKey("homework.id", ondelete="CASCADE"), index=True
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=text("now()")
    )


class HomeworkMaterialModel(Base):
    __tablename__ = "homework_material"

    homework_id: Mapped[HomeworkId] = mapped_column(
        ForeignKey("homework.id", ondelete="CASCADE"), primary_key=True
    )
    material_id: Mapped[MaterialId] = mapped_column(
        ForeignKey("material.id", ondelete="CASCADE"), primary_key=True, index=True
    )
    attached_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=text("now()")
    )


class HomeworkSubmissionModel(Base):
    __tablename__ = "homework_submission"
    __table_args__ = (
        UniqueConstraint("homework_id", "tutor_student_id"),
        CheckConstraint(
            "status IN ('DRAFT', 'SUBMITTED_ON_TIME', 'SUBMITTED_LATE', 'REVIEWED')",
            name="status",
        ),
        CheckConstraint(f"grade BETWEEN {MIN_GRADE} AND {MAX_GRADE}", name="grade"),
    )

    id: Mapped[HomeworkSubmissionId] = mapped_column(primary_key=True)
    homework_id: Mapped[HomeworkId] = mapped_column(ForeignKey("homework.id", ondelete="CASCADE"))
    tutor_student_id: Mapped[TutorStudentId] = mapped_column(
        ForeignKey("tutor_student.id", ondelete="CASCADE"), index=True
    )
    answer: Mapped[str | None] = mapped_column(Text)
    status: Mapped[str] = mapped_column(String(20))
    submitted_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    grade: Mapped[int | None] = mapped_column(SmallInteger)
    feedback: Mapped[str | None] = mapped_column(Text)
    feedback_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=text("now()")
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=text("now()")
    )


class SubmissionAttachmentModel(AttachmentColumns, Base):
    __tablename__ = "submission_attachment"
    __table_args__ = (attachment_kind_check(),)

    id: Mapped[SubmissionAttachmentId] = mapped_column(primary_key=True)
    submission_id: Mapped[HomeworkSubmissionId] = mapped_column(
        ForeignKey("homework_submission.id", ondelete="CASCADE"), index=True
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=text("now()")
    )
