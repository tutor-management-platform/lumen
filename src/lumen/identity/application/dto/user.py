from typing import Self
from zoneinfo import ZoneInfo

from pydantic import AwareDatetime, BaseModel, ConfigDict, Field

from lumen.identity.domain.entities import User
from lumen.identity.domain.enums import Role
from lumen.shared.domain.ids import UserId
from lumen.shared.domain.value_objects import Email, LocaleCode, PhoneNumber


class UpdateUserCommand(BaseModel):
    model_config = ConfigDict(extra="forbid")

    full_name: str | None = Field(default=None, min_length=1, max_length=150)
    phone_number: PhoneNumber | None = None
    bio: str | None = Field(default=None, max_length=1000)
    timezone: ZoneInfo | None = None
    locale: LocaleCode | None = None


class ChangePasswordCommand(BaseModel):
    model_config = ConfigDict(extra="forbid")

    current_password: str = Field(min_length=1)
    new_password: str = Field(min_length=8, max_length=128)


class UserProfile(BaseModel):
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
    has_password: bool
    created_at: AwareDatetime

    @classmethod
    def of(cls, user: User, photo_url: str | None) -> Self:
        return cls(
            id=user.id,
            email=user.email,
            full_name=user.full_name,
            phone=user.phone,
            photo_url=photo_url,
            bio=user.bio,
            role=user.role,
            timezone=user.timezone,
            locale=user.locale,
            is_active=user.is_active,
            has_password=user.has_password,
            created_at=user.created_at,
        )


class UserSummary(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UserId
    full_name: str
    email: Email
    photo_url: str | None = None
    role: Role

    @classmethod
    def of(cls, user: User) -> Self:
        return cls(
            id=user.id,
            full_name=user.full_name,
            email=user.email,
            photo_url=None,
            role=user.role,
        )
