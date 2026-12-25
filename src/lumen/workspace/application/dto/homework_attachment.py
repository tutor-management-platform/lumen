import re
from typing import Literal, Self
from uuid import UUID

from pydantic import AwareDatetime, BaseModel, ConfigDict, Field

from lumen.core.errors import InvalidInputError, InvalidStateError, ResourceNotFoundError
from lumen.core.storage import FileStorage, ObjectInfo
from lumen.material.domain.material import Material
from lumen.shared.domain.ids import HomeworkId
from lumen.workspace.domain.entities import HomeworkAttachment
from lumen.workspace.domain.enums import AttachmentKind, AttachmentSource

_OWN_UPLOAD = re.compile(r"[0-9a-f]{8}(-[0-9a-f]{4}){3}-[0-9a-f]{12}(\.[a-z0-9]{1,10})?")


class ReserveUploadCommand(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)

    file_name: str = Field(min_length=1, max_length=255)
    mime_type: str = Field(min_length=1, max_length=100)
    file_size_bytes: int = Field(gt=0)


def upload_prefix(homework_id: HomeworkId) -> str:
    return f"homeworks/{homework_id}"


async def uploaded_object(key: str, expected_prefix: str, storage: FileStorage) -> ObjectInfo:
    prefix, _, name = key.rpartition("/")
    if prefix != expected_prefix or not _OWN_UPLOAD.fullmatch(name):
        raise InvalidInputError("The key is not an upload reserved for this homework")
    try:
        stored = await storage.get_object_info(key)
    except ResourceNotFoundError as error:
        raise InvalidStateError("The file has not been uploaded yet") from error
    if stored.size_bytes == 0:
        raise InvalidInputError("The uploaded file is empty")
    return stored


class AttachFileCommand(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)

    kind: Literal[AttachmentKind.FILE] = AttachmentKind.FILE
    key: str = Field(min_length=1, max_length=512)
    file_name: str = Field(min_length=1, max_length=255)

    async def prepare(self, homework_id: HomeworkId, storage: FileStorage) -> HomeworkAttachment:
        stored = await uploaded_object(self.key, upload_prefix(homework_id), storage)
        return HomeworkAttachment(
            homework_id=homework_id,
            kind=self.kind,
            name=self.file_name,
            s3_object_key=self.key,
            mime_type=stored.content_type,
            file_size_bytes=stored.size_bytes,
        )


class AttachLinkCommand(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)

    kind: Literal[AttachmentKind.LINK] = AttachmentKind.LINK
    url: str
    name: str | None = None

    async def prepare(self, homework_id: HomeworkId, storage: FileStorage) -> HomeworkAttachment:
        return HomeworkAttachment(
            homework_id=homework_id, kind=self.kind, url=self.url, name=self.name
        )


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
