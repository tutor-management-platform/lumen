from contextlib import suppress
from datetime import timedelta

from lumen.core.email import EmailMessage, EmailRenderer, EmailSender
from lumen.core.errors import ExternalServiceError
from lumen.identity.application.dto.auth import RequestPasswordResetCommand
from lumen.identity.domain.interfaces.repositories import UserRepository
from lumen.identity.domain.interfaces.security import TokenService


class RequestPasswordResetUseCase:
    def __init__(
        self,
        user_repo: UserRepository,
        token_service: TokenService,
        email_sender: EmailSender,
        email_renderer: EmailRenderer,
        frontend_url: str,
        link_lifetime: timedelta,
    ) -> None:
        self.user_repo = user_repo
        self.token_service = token_service
        self.email_sender = email_sender
        self.email_renderer = email_renderer
        self.frontend_url = frontend_url.rstrip("/")
        self.link_lifetime = link_lifetime

    async def __call__(self, command: RequestPasswordResetCommand) -> None:
        user = await self.user_repo.get_by_email(command.email)
        if user is None or not user.is_active:
            return

        token = self.token_service.create_password_reset_token(user.id, user.token_version)
        text, html = self.email_renderer.render(
            "password_reset",
            reset_link=f"{self.frontend_url}/reset-password/{token}",
            minutes=int(self.link_lifetime.total_seconds() // 60),
        )
        message = EmailMessage(
            to=user.email, subject="Reset your Lumen password", text=text, html=html
        )
        with suppress(ExternalServiceError):
            await self.email_sender.send(message)
