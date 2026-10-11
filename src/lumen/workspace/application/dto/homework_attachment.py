from typing import Literal, Self
from uuid import UUID

from pydantic import AwareDatetime, BaseModel, ConfigDict, Field

from lumen.core.storage import FileStorage, PresignedUpload
from lumen.material.domain.entities import Material
from lumen.shared.domain.ids import HomeworkId
from lumen.workspace.domain.entities import HomeworkAttachment
from lumen.workspace.domain.enums import AttachmentKind, AttachmentSource


class AttachFileCommand(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)

    kind: Literal[AttachmentKind.FILE] = AttachmentKind.FILE
    file_name: str = Field(min_length=1, max_length=255)
    mime_type: str = Field(min_length=1, max_length=100)
    file_size_bytes: int = Field(gt=0)

    async def prepare(
        self, homework_id: HomeworkId, storage: FileStorage
    ) -> tuple[HomeworkAttachment, PresignedUpload | None]:
        upload = await storage.generate_presigned_upload_url(
            f"homeworks/{homework_id}", self.file_name, self.mime_type, self.file_size_bytes
        )
        attachment = HomeworkAttachment(
            homework_id=homework_id,
            kind=self.kind,
            name=self.file_name,
            s3_object_key=upload.key,
            mime_type=self.mime_type,
            file_size_bytes=self.file_size_bytes,
        )
        return attachment, upload


class AttachLinkCommand(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)

    kind: Literal[AttachmentKind.LINK] = AttachmentKind.LINK
    url: str
    name: str | None = None

    async def prepare(
        self, homework_id: HomeworkId, storage: FileStorage
    ) -> tuple[HomeworkAttachment, PresignedUpload | None]:
        attachment = HomeworkAttachment(
            homework_id=homework_id, kind=self.kind, url=self.url, name=self.name
        )
        return attachment, None


type AttachToHomeworkCommand = AttachFileCommand | AttachLinkCommand


class HomeworkAttachmentEntry(BaseModel):
    id: UUID
    kind: AttachmentKind
    source: AttachmentSource
    name: str | None
    attached_at: AwareDatetime
    mime_type: str | None = None
    file_size_bytes: int | None = None
    url: str | None = None

    @classmethod
    def of_upload(cls, attachment: HomeworkAttachment) -> Self:
        return cls(
            id=attachment.id,
            kind=attachment.kind,
            source=AttachmentSource.UPLOAD,
            name=attachment.name,
            attached_at=attachment.created_at,
            mime_type=attachment.mime_type,
            file_size_bytes=attachment.file_size_bytes,
            url=attachment.url,
        )

    @classmethod
    def of_material(cls, material: Material, attached_at: AwareDatetime) -> Self:
        return cls(
            id=material.id,
            kind=AttachmentKind.FILE,
            source=AttachmentSource.LIBRARY,
            name=material.title,
            attached_at=attached_at,
            mime_type=material.mime_type,
            file_size_bytes=material.file_size_bytes,
        )


class HomeworkAttachmentUpload(BaseModel):
    attachment: HomeworkAttachmentEntry
    upload: PresignedUpload | None
