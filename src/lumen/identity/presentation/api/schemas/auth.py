from pydantic import Field

from lumen.core.schemas.base import BaseSchema
from lumen.identity.domain.enums import Role
from lumen.shared.domain.value_objects import Email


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
