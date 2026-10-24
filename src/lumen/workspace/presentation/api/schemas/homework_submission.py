from typing import Annotated, Literal, Self

from pydantic import ConfigDict, Field

from lumen.core.schemas.base import BaseSchema, UtcTimestamp
from lumen.shared.domain.ids import (
    HomeworkId,
    HomeworkSubmissionId,
    SubmissionAttachmentId,
)
from lumen.workspace.application.dto import (
    AddedSubmissionAttachment,
    AddSubmissionFileCommand,
    AddSubmissionLinkCommand,
    SubmissionView,
    SubmitHomeworkCommand,
)
from lumen.workspace.domain.entities import SubmissionAttachment
from lumen.workspace.domain.entities.attachment import MAX_URL_LENGTH
from lumen.workspace.domain.enums import AttachmentKind, SubmissionStatus
from lumen.workspace.presentation.api.schemas.homework_attachment import HomeworkUploadResponse


class AddSubmissionFileRequest(BaseSchema):
    model_config = ConfigDict(str_strip_whitespace=True)

    kind: Literal["FILE"]
    file_name: str = Field(min_length=1, max_length=255)
    mime_type: str = Field(min_length=1, max_length=100)
    file_size_bytes: int = Field(gt=0)

    def to_command(self) -> AddSubmissionFileCommand:
        return AddSubmissionFileCommand(**self.model_dump(exclude={"kind"}))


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

    answer: str | None = None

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


class AddedSubmissionAttachmentResponse(BaseSchema):
    attachment: SubmissionAttachmentResponse
    upload: HomeworkUploadResponse | None = None

    @classmethod
    def of(cls, added: AddedSubmissionAttachment) -> Self:
        return cls(
            attachment=SubmissionAttachmentResponse.of(added.attachment),
            upload=HomeworkUploadResponse.model_validate(added.upload) if added.upload else None,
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
