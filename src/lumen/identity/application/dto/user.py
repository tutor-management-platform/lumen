from typing import Self
from zoneinfo import ZoneInfo

from pydantic import BaseModel, ConfigDict, Field

from lumen.identity.domain.entities import User
from lumen.identity.domain.enums import Role
from lumen.shared.domain.ids import UserId
from lumen.shared.domain.value_objects import Email, LocaleCode, PhoneNumber


class UpdateUserCommand(BaseModel):
    model_config = ConfigDict(extra="forbid")

    full_name: str | None = Field(default=None, min_length=1, max_length=150)
    phone_number: PhoneNumber | None = None
    avatar_url: str | None = Field(default=None, max_length=2048)
    bio: str | None = Field(default=None, max_length=1000)
    timezone: ZoneInfo | None = None
    locale: LocaleCode | None = None


class ChangePasswordCommand(BaseModel):
    model_config = ConfigDict(extra="forbid")

    current_password: str = Field(min_length=1)
    new_password: str = Field(min_length=8, max_length=128)


class UserSummary(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UserId
    full_name: str
    email: Email
    avatar_url: str | None
    role: Role

    @classmethod
    def of(cls, user: User) -> Self:
        return cls.model_validate(user)
