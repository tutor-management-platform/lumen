from datetime import datetime

from sqlalchemy import (
    CheckConstraint,
    DateTime,
    ForeignKey,
    SmallInteger,
    String,
    Text,
    UniqueConstraint,
    text,
)
from sqlalchemy.orm import Mapped, mapped_column

from lumen.core.db.base import Base
from lumen.shared.domain.ids import (
    HomeworkId,
    HomeworkSubmissionId,
    SubmissionAttachmentId,
    TutorStudentId,
)
from lumen.workspace.domain.entities.homework_submission import MAX_GRADE, MIN_GRADE
from lumen.workspace.infrastructure.db.models.attachment_columns import (
    AttachmentColumns,
    attachment_kind_check,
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
