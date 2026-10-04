from pydantic import BaseModel, ConfigDict, Field

from lumen.core.storage import PresignedUpload
from lumen.shared.domain.ids import SubmissionAttachmentId
from lumen.workspace.domain.entities import HomeworkSubmission


class NewAttachment(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)

    file_name: str = Field(min_length=1, max_length=255)
    mime_type: str = Field(min_length=1, max_length=100)
    file_size_bytes: int = Field(gt=0)


class SubmitHomeworkCommand(BaseModel):
    model_config = ConfigDict(extra="forbid")

    answer: str | None = None
    kept_attachment_ids: list[SubmissionAttachmentId] = Field(default_factory=list)
    new_attachments: list[NewAttachment] = Field(default_factory=list)


class AttachmentUpload(BaseModel):
    attachment_id: SubmissionAttachmentId
    upload: PresignedUpload


class SubmissionReceipt(BaseModel):
    submission: HomeworkSubmission
    uploads: list[AttachmentUpload]
