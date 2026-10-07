from typing import Self
from urllib.parse import urlsplit

from pydantic import BaseModel, ConfigDict, Field, model_validator

from lumen.workspace.domain.enums import AttachmentKind

MAX_URL_LENGTH = 2048


class Attachment(BaseModel):
    model_config = ConfigDict(from_attributes=True, str_strip_whitespace=True)

    kind: AttachmentKind
    name: str | None = Field(default=None, min_length=1, max_length=255)
    url: str | None = Field(default=None, max_length=MAX_URL_LENGTH)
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
        else:
            if self.url is None or any(column is not None for column in file_columns):
                raise ValueError("A link needs a url and no file details")
            parts = urlsplit(self.url)
            if parts.scheme not in {"http", "https"} or not parts.netloc:
                raise ValueError("A link must be an http or https url")
        return self
