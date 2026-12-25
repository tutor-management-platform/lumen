from lumen.core.config import Settings
from lumen.core.db.uow import UnitOfWork
from lumen.core.email import EmailSender
from lumen.core.outbox import OutboxHandler, OutboxMessage
from lumen.identity.application.password_reset import (
    SendPasswordResetEmail,
    SendPasswordResetEmailUseCase,
)
from lumen.identity.presentation.dependencies.adapters import get_token_service, get_user_repository
from lumen.identity.presentation.dependencies.auth import get_email_renderer
from lumen.shared.domain.ids import UserId


def get_send_password_reset_email_use_case(
    uow: UnitOfWork, email_sender: EmailSender, settings: Settings
) -> SendPasswordResetEmailUseCase:
    return SendPasswordResetEmailUseCase(
        get_user_repository(uow.session),
        get_token_service(settings),
        email_sender,
        get_email_renderer(),
        settings.frontend_url,
        settings.password_reset_token_expiration,
    )


def outbox_handlers(email_sender: EmailSender, settings: Settings) -> dict[str, OutboxHandler]:
    async def send_password_reset_email(uow: UnitOfWork, message: OutboxMessage) -> None:
        use_case = get_send_password_reset_email_use_case(uow, email_sender, settings)
        await use_case(UserId(message.aggregate_id))

    return {SendPasswordResetEmail.__name__: send_password_reset_email}
