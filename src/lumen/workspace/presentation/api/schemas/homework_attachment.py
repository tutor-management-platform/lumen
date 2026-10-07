from typing import Annotated, Literal, Self
from uuid import UUID

from pydantic import ConfigDict, Field

from lumen.core.schemas.base import BaseSchema, UtcTimestamp
from lumen.material.presentation.api.schemas.material import UploadTargetResponse
from lumen.shared.domain.ids import MaterialId
from lumen.workspace.application.dto import (
    AttachFileCommand,
    AttachLinkCommand,
    HomeworkAttachmentUpload,
)
from lumen.workspace.domain.entities.attachment import MAX_URL_LENGTH
from lumen.workspace.domain.enums import AttachmentKind, AttachmentSource


class AttachFileRequest(BaseSchema):
    model_config = ConfigDict(str_strip_whitespace=True)

    kind: Literal["FILE"]
    file_name: str = Field(min_length=1, max_length=255)
    mime_type: str = Field(min_length=1, max_length=100)
    file_size_bytes: int = Field(gt=0)

    def to_command(self) -> AttachFileCommand:
        return AttachFileCommand(
            file_name=self.file_name,
            mime_type=self.mime_type,
            file_size_bytes=self.file_size_bytes,
        )


class AttachLinkRequest(BaseSchema):
    model_config = ConfigDict(str_strip_whitespace=True)

    kind: Literal["LINK"]
    url: str = Field(min_length=1, max_length=MAX_URL_LENGTH)
    name: str | None = Field(default=None, min_length=1, max_length=255)

    def to_command(self) -> AttachLinkCommand:
        return AttachLinkCommand(url=self.url, name=self.name)


AttachToHomeworkRequest = Annotated[
    AttachFileRequest | AttachLinkRequest, Field(discriminator="kind")
]


class AttachHomeworkMaterialRequest(BaseSchema):
    material_id: MaterialId


class HomeworkAttachmentResponse(BaseSchema):
    id: UUID
    kind: AttachmentKind
    source: AttachmentSource
    name: str | None
    attached_at: UtcTimestamp
    mime_type: str | None = None
    file_size_bytes: int | None = None
    url: str | None = None


class HomeworkAttachmentUploadResponse(BaseSchema):
    attachment: HomeworkAttachmentResponse
    upload: UploadTargetResponse | None = None

    @classmethod
    def of(cls, created: HomeworkAttachmentUpload) -> Self:
        return cls(
            attachment=HomeworkAttachmentResponse.model_validate(
                created.attachment, from_attributes=True
            ),
            upload=UploadTargetResponse.model_validate(created.upload, from_attributes=True)
            if created.upload
            else None,
        )


class HomeworkAttachmentDownloadResponse(BaseSchema):
    url: str
