from typing import Annotated, Literal, Self

from pydantic import ConfigDict, Field

from lumen.core.schemas.base import BaseSchema, UtcTimestamp
from lumen.shared.domain.ids import (
    HomeworkId,
    HomeworkSubmissionId,
    SubmissionAttachmentId,
    TutorStudentId,
    UserId,
)
from lumen.shared.domain.value_objects import Email
from lumen.workspace.application.dto import (
    MAX_ANSWER_LENGTH,
    MAX_FEEDBACK_LENGTH,
    AddSubmissionFileCommand,
    AddSubmissionLinkCommand,
    GradeSubmissionCommand,
    HomeworkSubmissionEntry,
    SubmissionView,
    SubmitHomeworkCommand,
)
from lumen.workspace.domain.entities import HomeworkSubmission, SubmissionAttachment
from lumen.workspace.domain.entities.attachment import MAX_URL_LENGTH
from lumen.workspace.domain.entities.homework_submission import MAX_GRADE, MIN_GRADE
from lumen.workspace.domain.enums import AttachmentKind, SubmissionStatus


class AddSubmissionFileRequest(BaseSchema):
    model_config = ConfigDict(str_strip_whitespace=True)

    kind: Literal["FILE"]
    key: str = Field(min_length=1, max_length=512)
    file_name: str = Field(min_length=1, max_length=255)

    def to_command(self) -> AddSubmissionFileCommand:
        return AddSubmissionFileCommand(key=self.key, file_name=self.file_name)


class AddSubmissionLinkRequest(BaseSchema):
    model_config = ConfigDict(str_strip_whitespace=True)

    kind: Literal["LINK"]
    url: str = Field(min_length=1, max_length=MAX_URL_LENGTH)
    name: str | None = Field(default=None, min_length=1, max_length=255)

    def to_command(self) -> AddSubmissionLinkCommand:
        return AddSubmissionLinkCommand(url=self.url, name=self.name)


AddSubmissionAttachmentRequest = Annotated[
    AddSubmissionFileRequest | AddSubmissionLinkRequest, Field(discriminator="kind")
]


class SubmitHomeworkRequest(BaseSchema):
    model_config = ConfigDict(str_strip_whitespace=True)

    answer: str | None = Field(default=None, max_length=MAX_ANSWER_LENGTH)

    def to_command(self) -> SubmitHomeworkCommand:
        return SubmitHomeworkCommand(answer=self.answer)


class GradeSubmissionRequest(BaseSchema):
    model_config = ConfigDict(str_strip_whitespace=True)

    grade: int = Field(ge=MIN_GRADE, le=MAX_GRADE)
    feedback: str | None = Field(default=None, max_length=MAX_FEEDBACK_LENGTH)

    def to_command(self) -> GradeSubmissionCommand:
        return GradeSubmissionCommand(grade=self.grade, feedback=self.feedback)


class SubmissionAttachmentResponse(BaseSchema):
    id: SubmissionAttachmentId
    kind: AttachmentKind
    name: str | None
    attached_at: UtcTimestamp
    mime_type: str | None = None
    file_size_bytes: int | None = None
    url: str | None = None

    @classmethod
    def of(cls, attachment: SubmissionAttachment) -> Self:
        return cls(
            id=attachment.id,
            kind=attachment.kind,
            name=attachment.name,
            attached_at=attachment.created_at,
            mime_type=attachment.mime_type,
            file_size_bytes=attachment.file_size_bytes,
            url=attachment.url,
        )


class HomeworkSubmissionResponse(BaseSchema):
    id: HomeworkSubmissionId
    homework_id: HomeworkId
    answer: str | None
    status: SubmissionStatus
    submitted_at: UtcTimestamp | None
    grade: int | None
    feedback: str | None
    feedback_at: UtcTimestamp | None
    attachments: list[SubmissionAttachmentResponse]

    @classmethod
    def of(cls, view: SubmissionView) -> Self:
        submission = view.submission
        return cls(
            id=submission.id,
            homework_id=submission.homework_id,
            answer=submission.answer,
            status=submission.status,
            submitted_at=submission.submitted_at,
            grade=submission.grade,
            feedback=submission.feedback,
            feedback_at=submission.feedback_at,
            attachments=[SubmissionAttachmentResponse.of(item) for item in view.attachments],
        )


class SubmissionSummaryResponse(BaseSchema):
    id: HomeworkSubmissionId
    status: SubmissionStatus
    submitted_at: UtcTimestamp | None
    grade: int | None

    @classmethod
    def of(cls, submission: HomeworkSubmission) -> Self:
        return cls(
            id=submission.id,
            status=submission.status,
            submitted_at=submission.submitted_at,
            grade=submission.grade,
        )


class HomeworkSubmissionEntryResponse(BaseSchema):
    tutor_student_id: TutorStudentId
    student_id: UserId
    full_name: str
    email: Email
    submission: SubmissionSummaryResponse | None

    @classmethod
    def of(cls, entry: HomeworkSubmissionEntry) -> Self:
        return cls(
            tutor_student_id=entry.tutor_student_id,
            student_id=entry.student.id,
            full_name=entry.student.full_name,
            email=entry.student.email,
            submission=SubmissionSummaryResponse.of(entry.submission) if entry.submission else None,
        )
