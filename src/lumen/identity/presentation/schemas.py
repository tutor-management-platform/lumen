from zoneinfo import ZoneInfo

from pydantic import MISSING, ConfigDict, Field

from lumen.core.schemas.base import BaseSchema, UtcTimestamp
from lumen.identity.domain.oauth import IntegrationPermission, OAuthProvider
from lumen.identity.domain.user import Role
from lumen.shared.domain.ids import UserId
from lumen.shared.domain.value_objects import Email, LocaleCode, PhoneNumber


class RegisterRequest(BaseSchema):
    email: Email
    password: str = Field(min_length=8, max_length=128)
    full_name: str = Field(min_length=1, max_length=150)
    role: Role


class LoginRequest(BaseSchema):
    email: Email
    password: str = Field(min_length=1)


class ChangePasswordRequest(BaseSchema):
    current_password: str = Field(min_length=1)
    new_password: str = Field(min_length=8, max_length=128)


class PasswordResetRequest(BaseSchema):
    email: Email


class PasswordResetConfirmRequest(BaseSchema):
    token: str = Field(min_length=1)
    new_password: str = Field(min_length=8, max_length=128)


class GoogleSignupRequest(BaseSchema):
    role: Role


class GoogleSignupResponse(BaseSchema):
    email: Email
    full_name: str | None
    photo_url: str | None


class IntegrationPermissionResponse(BaseSchema):
    permission: IntegrationPermission
    enabled: bool


class IntegrationResponse(BaseSchema):
    provider: OAuthProvider
    connected: bool
    account_email: Email | None
    permissions: list[IntegrationPermissionResponse]


class UserUpdateRequest(BaseSchema):
    full_name: str | MISSING = Field(default=MISSING, min_length=1, max_length=150)
    phone_number: PhoneNumber | MISSING | None = MISSING
    bio: str | MISSING | None = Field(default=MISSING, max_length=1000)
    timezone: ZoneInfo | MISSING = MISSING
    locale: LocaleCode | MISSING = MISSING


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
    has_password: bool
    created_at: UtcTimestamp


class AvatarUploadRequest(BaseSchema):
    model_config = ConfigDict(str_strip_whitespace=True)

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
