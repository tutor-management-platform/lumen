from pydantic import BaseModel, ConfigDict, Field

from lumen.identity.domain.enums import Role
from lumen.shared.domain.value_objects import Email


class RegisterUserCommand(BaseModel):
    model_config = ConfigDict(extra="forbid")

    email: Email
    password: str = Field(min_length=8, max_length=128)
    full_name: str = Field(min_length=1, max_length=150)
    role: Role


class LoginCommand(BaseModel):
    model_config = ConfigDict(extra="forbid")

    email: Email
    password: str = Field(min_length=1)


class RefreshTokenCommand(BaseModel):
    model_config = ConfigDict(extra="forbid")

    refresh_token: str = Field(min_length=1)


class RequestPasswordResetCommand(BaseModel):
    model_config = ConfigDict(extra="forbid")

    email: Email


class SendPasswordResetEmail(BaseModel):
    pass


class ResetPasswordCommand(BaseModel):
    model_config = ConfigDict(extra="forbid")

    token: str = Field(min_length=1)
    new_password: str = Field(min_length=8, max_length=128)


class TokenPair(BaseModel):
    access_token: str
    refresh_token: str
