from zoneinfo import ZoneInfo

from pydantic import ConfigDict, Field

from lumen.core.schemas.base import BaseSchema, UtcTimestamp
from lumen.identity.domain.enums import Role
from lumen.shared.domain.ids import UserId
from lumen.shared.domain.value_objects import Email, LocaleCode, PhoneNumber


class UserUpdateRequest(BaseSchema):
    full_name: str | None = Field(default=None, min_length=1, max_length=150)
    phone_number: PhoneNumber | None = None
    bio: str | None = Field(default=None, max_length=1000)
    timezone: ZoneInfo | None = None
    locale: LocaleCode | None = None


class UserResponse(BaseSchema):
    id: UserId
    email: Email
    full_name: str
    phone: PhoneNumber | None
    photo_url: str | None
    bio: str | None
    role: Role
    timezone: ZoneInfo
    locale: LocaleCode
    is_active: bool
    created_at: UtcTimestamp


class AvatarUploadRequest(BaseSchema):
    model_config = ConfigDict(str_strip_whitespace=True)

    file_name: str = Field(min_length=1, max_length=255)
    mime_type: str = Field(min_length=1, max_length=100)
    file_size_bytes: int = Field(gt=0)


class AvatarUploadResponse(BaseSchema):
    key: str
    url: str
    required_headers: dict[str, str]
    expires_at: UtcTimestamp


class AvatarConfirmRequest(BaseSchema):
    model_config = ConfigDict(str_strip_whitespace=True)

    key: str = Field(min_length=1, max_length=512)
