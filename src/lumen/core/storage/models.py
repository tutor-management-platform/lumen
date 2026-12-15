import re
from pathlib import PurePosixPath
from urllib.parse import quote

from pydantic import AwareDatetime, BaseModel, ConfigDict, Field
from uuid6 import uuid7

_SAFE_EXTENSION = re.compile(r"^\.[a-z0-9]{1,10}$")


def _extension(filename: str) -> str:
    suffix = PurePosixPath(filename).suffix.lower()
    return suffix if _SAFE_EXTENSION.match(suffix) else ""


def build_key(prefix: str, filename: str) -> str:
    return f"{prefix.strip('/')}/{uuid7()}{_extension(filename)}"


def content_disposition(filename: str, inline: bool = False) -> str:
    fallback = filename.encode("ascii", "replace").decode("ascii")
    fallback = re.sub(r'[\\"\x00-\x1f\x7f]', "_", fallback) or "download"
    kind = "inline" if inline else "attachment"
    return f"{kind}; filename=\"{fallback}\"; filename*=UTF-8''{quote(filename, safe='')}"


class PresignedUpload(BaseModel):
    model_config = ConfigDict(frozen=True)

    key: str
    url: str
    required_headers: dict[str, str]
    expires_at: AwareDatetime


class ObjectInfo(BaseModel):
    model_config = ConfigDict(frozen=True)

    key: str
    size_bytes: int = Field(ge=0)
    content_type: str
