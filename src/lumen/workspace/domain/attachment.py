from typing import Annotated, Self
from urllib.parse import urlsplit

from pydantic import (
    AfterValidator,
    AwareDatetime,
    BaseModel,
    ConfigDict,
    Field,
    StringConstraints,
    model_validator,
)
from uuid6 import uuid7

from lumen.shared.domain.enums import CaseInsensitiveStrEnum
from lumen.shared.domain.ids import HomeworkAttachmentId, HomeworkId, MaterialId
from lumen.shared.domain.mixins import utcnow

MAX_URL_LENGTH = 2048


def _check_web_address(value: str) -> str:
    parts = urlsplit(value)
    if parts.scheme not in {"http", "https"} or not parts.netloc:
        raise ValueError("A link must be an http or https url")
    return value


LinkUrl = Annotated[
    str,
    StringConstraints(min_length=1, max_length=MAX_URL_LENGTH),
    AfterValidator(_check_web_address),
]


class AttachmentKind(CaseInsensitiveStrEnum):
    FILE = "FILE"
    LINK = "LINK"


class AttachmentSource(CaseInsensitiveStrEnum):
    UPLOAD = "UPLOAD"
    LIBRARY = "LIBRARY"


class Attachment(BaseModel):
    model_config = ConfigDict(from_attributes=True, str_strip_whitespace=True)

    kind: AttachmentKind
    name: str | None = Field(default=None, min_length=1, max_length=255)
    url: LinkUrl | None = None
    s3_object_key: str | None = Field(default=None, min_length=1, max_length=512)
    mime_type: str | None = Field(default=None, min_length=1, max_length=100)
    file_size_bytes: int | None = Field(default=None, gt=0)

    @model_validator(mode="after")
    def fits_its_kind(self) -> Self:
        file_columns = (self.s3_object_key, self.mime_type, self.file_size_bytes)
        if self.kind is AttachmentKind.FILE:
            if self.name is None or None in file_columns or self.url is not None:
                raise ValueError(
                    "A file needs a name, a storage key, a type and a size, and no url"
                )
        elif self.url is None or any(column is not None for column in file_columns):
            raise ValueError("A link needs a url and no file details")
        return self


class HomeworkAttachment(Attachment):
    id: HomeworkAttachmentId = Field(default_factory=lambda: HomeworkAttachmentId(uuid7()))
    homework_id: HomeworkId
    created_at: AwareDatetime = Field(default_factory=utcnow)


class HomeworkMaterial(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    homework_id: HomeworkId
    material_id: MaterialId
    attached_at: AwareDatetime = Field(default_factory=utcnow)
