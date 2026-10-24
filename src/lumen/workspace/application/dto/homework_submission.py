from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

from lumen.core.storage import PresignedUpload
from lumen.shared.domain.ids import HomeworkId, HomeworkSubmissionId
from lumen.workspace.domain.entities import HomeworkSubmission, SubmissionAttachment
from lumen.workspace.domain.entities.attachment import MAX_URL_LENGTH
from lumen.workspace.domain.enums import AttachmentKind


def submission_prefix(homework_id: HomeworkId, submission_id: HomeworkSubmissionId) -> str:
    return f"homeworks/{homework_id}/submissions/{submission_id}"


class AddSubmissionFileCommand(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)

    kind: Literal[AttachmentKind.FILE] = AttachmentKind.FILE
    file_name: str = Field(min_length=1, max_length=255)
    mime_type: str = Field(min_length=1, max_length=100)
    file_size_bytes: int = Field(gt=0)


class AddSubmissionLinkCommand(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)

    kind: Literal[AttachmentKind.LINK] = AttachmentKind.LINK
    url: str = Field(min_length=1, max_length=MAX_URL_LENGTH)
    name: str | None = Field(default=None, min_length=1, max_length=255)


type AddSubmissionAttachmentCommand = AddSubmissionFileCommand | AddSubmissionLinkCommand


class SubmitHomeworkCommand(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)

    answer: str | None = None


class AddedSubmissionAttachment(BaseModel):
    attachment: SubmissionAttachment
    upload: PresignedUpload | None = None


class SubmissionView(BaseModel):
    submission: HomeworkSubmission
    attachments: list[SubmissionAttachment]
