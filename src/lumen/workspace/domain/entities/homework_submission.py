from datetime import datetime
from typing import Self

from pydantic import AwareDatetime, BaseModel, ConfigDict, Field, model_validator
from uuid6 import uuid7

from lumen.shared.domain.ids import (
    HomeworkId,
    HomeworkSubmissionId,
    SubmissionAttachmentId,
    UserId,
)
from lumen.shared.domain.mixins import TimestampMixin, utcnow

MAX_ANSWER_LENGTH = 10_000
MAX_ATTACHMENTS = 10


class SubmissionAttachment(BaseModel):
    model_config = ConfigDict(from_attributes=True, frozen=True)

    id: SubmissionAttachmentId = Field(default_factory=lambda: SubmissionAttachmentId(uuid7()))
    file_name: str = Field(min_length=1, max_length=255)
    mime_type: str = Field(min_length=1, max_length=100)
    file_size_bytes: int = Field(gt=0)
    s3_object_key: str = Field(min_length=1, max_length=512)


def _is_late(submitted_at: datetime, due_date: datetime | None) -> bool:
    return due_date is not None and submitted_at > due_date


class HomeworkSubmission(TimestampMixin):
    model_config = ConfigDict(from_attributes=True)

    id: HomeworkSubmissionId = Field(default_factory=lambda: HomeworkSubmissionId(uuid7()))
    homework_id: HomeworkId
    student_id: UserId
    answer: str | None = Field(default=None, max_length=MAX_ANSWER_LENGTH)
    attachments: list[SubmissionAttachment] = Field(
        default_factory=list, max_length=MAX_ATTACHMENTS
    )
    submitted_at: AwareDatetime = Field(default_factory=utcnow)
    late: bool = False

    @model_validator(mode="after")
    def has_content(self) -> Self:
        if not (self.answer and self.answer.strip()) and not self.attachments:
            raise ValueError("A submission needs an answer, an attachment or both")
        return self

    @classmethod
    def submit(
        cls,
        homework_id: HomeworkId,
        student_id: UserId,
        due_date: datetime | None,
        answer: str | None,
        attachments: list[SubmissionAttachment],
    ) -> Self:
        submitted_at = utcnow()
        return cls(
            homework_id=homework_id,
            student_id=student_id,
            answer=answer,
            attachments=attachments,
            submitted_at=submitted_at,
            late=_is_late(submitted_at, due_date),
        )

    def replace(
        self,
        due_date: datetime | None,
        answer: str | None,
        attachments: list[SubmissionAttachment],
    ) -> Self:
        submitted_at = utcnow()
        return type(self)(
            id=self.id,
            homework_id=self.homework_id,
            student_id=self.student_id,
            answer=answer,
            attachments=attachments,
            submitted_at=submitted_at,
            late=_is_late(submitted_at, due_date),
            created_at=self.created_at,
            updated_at=submitted_at,
        )
