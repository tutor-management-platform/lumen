from typing import Annotated
from zoneinfo import ZoneInfo

from pydantic import Field, PlainSerializer

from lumen.core.schemas.base import BaseSchema, UtcTimestamp
from lumen.identity.domain.enums import Role
from lumen.shared.domain.ids import UserId
from lumen.shared.domain.value_objects import Email, LocaleCode, PhoneNumber


def _timezone_key(value: ZoneInfo) -> str:
    return value.key


Timezone = Annotated[ZoneInfo, PlainSerializer(_timezone_key, return_type=str)]


class UserUpdateRequest(BaseSchema):
    full_name: str | None = Field(default=None, min_length=1, max_length=150)
    phone_number: PhoneNumber | None = None
    avatar_url: str | None = Field(default=None, max_length=2048)
    bio: str | None = Field(default=None, max_length=1000)
    timezone: ZoneInfo | None = None
    locale: LocaleCode | None = None


class UserResponse(BaseSchema):
    id: UserId
    email: Email
    full_name: str
    phone: PhoneNumber | None
    avatar_url: str | None
    bio: str | None
    role: Role
    timezone: Timezone
    locale: LocaleCode
    is_active: bool
    created_at: UtcTimestamp
