from datetime import datetime

from sqlalchemy import (
    BigInteger,
    Boolean,
    CheckConstraint,
    DateTime,
    ForeignKey,
    String,
    Text,
    UniqueConstraint,
    text,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from lumen.core.db.base import Base
from lumen.shared.domain.ids import (
    HomeworkId,
    HomeworkSubmissionId,
    SubmissionAttachmentId,
    UserId,
)


class HomeworkSubmissionModel(Base):
    __tablename__ = "homework_submission"
    __table_args__ = (UniqueConstraint("homework_id", "student_id"),)

    id: Mapped[HomeworkSubmissionId] = mapped_column(primary_key=True)
    homework_id: Mapped[HomeworkId] = mapped_column(ForeignKey("homework.id", ondelete="CASCADE"))
    student_id: Mapped[UserId] = mapped_column(
        ForeignKey("user.id", ondelete="CASCADE"), index=True
    )
    answer: Mapped[str | None] = mapped_column(Text)
    submitted_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    late: Mapped[bool] = mapped_column(Boolean)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=text("now()")
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=text("now()")
    )

    attachments: Mapped[list["SubmissionAttachmentModel"]] = relationship(
        lazy="selectin", cascade="all, delete-orphan", order_by="SubmissionAttachmentModel.id"
    )


class SubmissionAttachmentModel(Base):
    __tablename__ = "submission_attachment"
    __table_args__ = (CheckConstraint("file_size_bytes > 0", name="file_size_bytes"),)

    id: Mapped[SubmissionAttachmentId] = mapped_column(primary_key=True)
    submission_id: Mapped[HomeworkSubmissionId] = mapped_column(
        ForeignKey("homework_submission.id", ondelete="CASCADE"), index=True
    )
    file_name: Mapped[str] = mapped_column(String(255))
    mime_type: Mapped[str] = mapped_column(String(100))
    file_size_bytes: Mapped[int] = mapped_column(BigInteger)
    s3_object_key: Mapped[str] = mapped_column(String(512))
