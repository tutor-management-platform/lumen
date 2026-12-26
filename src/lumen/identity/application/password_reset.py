import logging
from dataclasses import dataclass
from datetime import timedelta
from pathlib import Path

from pydantic import BaseModel, ConfigDict, Field

from lumen.core.db.uow import UnitOfWork
from lumen.core.email import EmailMessage, EmailRenderer, EmailSender
from lumen.core.outbox import Outbox
from lumen.identity.application.ports import PasswordHasher, PasswordResetClaims, TokenService
from lumen.identity.domain.exceptions import InvalidResetTokenError
from lumen.identity.domain.ports import UserRepository
from lumen.shared.domain.ids import UserId
from lumen.shared.domain.value_objects import Email
from lumen.shared.errors import AuthenticationError

log = logging.getLogger(__name__)

TEMPLATES = Path(__file__).parent / "templates"
INVALID_LINK = "The reset link is invalid or has expired"


class RequestPasswordResetCommand(BaseModel):
    model_config = ConfigDict(extra="forbid")

    email: Email


class SendPasswordResetEmail(BaseModel):
    pass


class ResetPasswordCommand(BaseModel):
    model_config = ConfigDict(extra="forbid")

    token: str = Field(min_length=1)
    new_password: str = Field(min_length=8, max_length=128)


@dataclass(frozen=True, slots=True)
class RequestPasswordResetUseCase:
    uow: UnitOfWork
    user_repo: UserRepository
    outbox: Outbox

    async def __call__(self, command: RequestPasswordResetCommand) -> None:
        user = await self.user_repo.get_by_email(command.email)
        if user is None or not user.is_active:
            return

        await self.outbox.enqueue(user.id, SendPasswordResetEmail())
        await self.uow.commit()


@dataclass(frozen=True, slots=True)
class SendPasswordResetEmailUseCase:
    user_repo: UserRepository
    token_service: TokenService
    email_sender: EmailSender
    email_renderer: EmailRenderer
    frontend_url: str
    link_lifetime: timedelta

    async def __call__(self, user_id: UserId) -> None:
        user = await self.user_repo.get_by_id(user_id)
        if user is None or not user.is_active:
            return

        token = self.token_service.create_password_reset_token(user.id, user.token_version)
        text, html = self.email_renderer.render(
            "password_reset",
            reset_link=f"{self.frontend_url.rstrip('/')}/reset-password/{token}",
            minutes=int(self.link_lifetime.total_seconds() // 60),
        )
        message = EmailMessage(
            to=user.email, subject="Reset your Lumen password", text=text, html=html
        )
        await self.email_sender.send(message)


@dataclass(frozen=True, slots=True)
class ResetPasswordUseCase:
    uow: UnitOfWork
    user_repo: UserRepository
    password_hasher: PasswordHasher
    token_service: TokenService

    async def __call__(self, command: ResetPasswordCommand) -> None:
        claims = self._claims(command.token)

        user = await self.user_repo.get_for_update(claims.user_id)
        if user is None or not user.is_active or user.token_version != claims.token_version:
            raise InvalidResetTokenError(INVALID_LINK)

        user.change_password(await self.password_hasher.hash(command.new_password))
        await self.user_repo.update(user)
        await self.uow.commit()
        log.info("password reset for user %s", user.id)

    def _claims(self, token: str) -> PasswordResetClaims:
        try:
            return self.token_service.decode_password_reset_token(token)
        except AuthenticationError as error:
            raise InvalidResetTokenError(INVALID_LINK) from error
