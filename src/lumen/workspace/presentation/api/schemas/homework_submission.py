from typing import Annotated, Literal, Self

from pydantic import ConfigDict, Field

from lumen.core.schemas.base import BaseSchema, UtcTimestamp
from lumen.shared.domain.ids import (
    HomeworkId,
    HomeworkSubmissionId,
    SubmissionAttachmentId,
)
from lumen.workspace.application.dto import (
    MAX_ANSWER_LENGTH,
    AddSubmissionFileCommand,
    AddSubmissionLinkCommand,
    SubmissionView,
    SubmitHomeworkCommand,
)
from lumen.workspace.domain.entities import SubmissionAttachment
from lumen.workspace.domain.entities.attachment import MAX_URL_LENGTH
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
            feedback=submission.feedback,
            feedback_at=submission.feedback_at,
            attachments=[SubmissionAttachmentResponse.of(item) for item in view.attachments],
        )
