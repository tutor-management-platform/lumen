from typing import Self

from pydantic import ConfigDict, Field

from lumen.core.schemas.base import BaseSchema, UtcTimestamp
from lumen.shared.domain.ids import HomeworkId, HomeworkSubmissionId, SubmissionAttachmentId
from lumen.workspace.application.dto.homework_submission import (
    NewAttachment,
    SubmissionReceipt,
    SubmitHomeworkCommand,
)
from lumen.workspace.domain.entities import HomeworkSubmission
from lumen.workspace.domain.entities.homework_submission import MAX_ANSWER_LENGTH, MAX_ATTACHMENTS


class NewAttachmentRequest(BaseSchema):
    model_config = ConfigDict(str_strip_whitespace=True)

    file_name: str = Field(min_length=1, max_length=255)
    mime_type: str = Field(min_length=1, max_length=100)
    file_size_bytes: int = Field(gt=0)


class SubmitHomeworkRequest(BaseSchema):
    answer: str | None = Field(default=None, max_length=MAX_ANSWER_LENGTH)
    kept_attachment_ids: list[SubmissionAttachmentId] = Field(
        default_factory=list, max_length=MAX_ATTACHMENTS
    )
    new_attachments: list[NewAttachmentRequest] = Field(
        default_factory=list, max_length=MAX_ATTACHMENTS
    )

    def to_command(self) -> SubmitHomeworkCommand:
        return SubmitHomeworkCommand(
            answer=self.answer,
            kept_attachment_ids=self.kept_attachment_ids,
            new_attachments=[
                NewAttachment(**attachment.model_dump()) for attachment in self.new_attachments
            ],
        )


class SubmissionAttachmentResponse(BaseSchema):
    id: SubmissionAttachmentId
    file_name: str
    mime_type: str
    file_size_bytes: int


class HomeworkSubmissionResponse(BaseSchema):
    id: HomeworkSubmissionId
    homework_id: HomeworkId
    answer: str | None
    attachments: list[SubmissionAttachmentResponse]
    submitted_at: UtcTimestamp
    late: bool

    @classmethod
    def of(cls, submission: HomeworkSubmission) -> Self:
        return cls(
            id=submission.id,
            homework_id=submission.homework_id,
            answer=submission.answer,
            attachments=[
                SubmissionAttachmentResponse.model_validate(attachment, from_attributes=True)
                for attachment in submission.attachments
            ],
            submitted_at=submission.submitted_at,
            late=submission.late,
        )


class AttachmentUploadResponse(BaseSchema):
    attachment_id: SubmissionAttachmentId
    url: str
    required_headers: dict[str, str]
    expires_at: UtcTimestamp


class SubmissionReceiptResponse(BaseSchema):
    submission: HomeworkSubmissionResponse
    uploads: list[AttachmentUploadResponse]

    @classmethod
    def of(cls, receipt: SubmissionReceipt) -> Self:
        return cls(
            submission=HomeworkSubmissionResponse.of(receipt.submission),
            uploads=[
                AttachmentUploadResponse(
                    attachment_id=item.attachment_id,
                    url=item.upload.url,
                    required_headers=item.upload.required_headers,
                    expires_at=item.upload.expires_at,
                )
                for item in receipt.uploads
            ],
        )


class AttachmentDownloadResponse(BaseSchema):
    url: str
