from lumen.core.config import Settings
from lumen.core.db.uow import UnitOfWork
from lumen.core.email import EmailSender
from lumen.identity.application.usecases.auth import SendPasswordResetEmailUseCase
from lumen.identity.presentation.api.dependencies import (
    get_email_renderer,
    get_token_service,
    get_user_repository,
)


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
