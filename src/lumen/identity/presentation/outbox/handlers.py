from lumen.core.config import Settings
from lumen.core.db.uow import UnitOfWork
from lumen.core.email import EmailSender
from lumen.core.outbox import OutboxHandler, OutboxMessage
from lumen.identity.application.dto.auth import SendPasswordResetEmail
from lumen.identity.presentation.outbox.dependencies import (
    get_send_password_reset_email_use_case,
)
from lumen.shared.domain.ids import UserId


def outbox_handlers(email_sender: EmailSender, settings: Settings) -> dict[str, OutboxHandler]:
    async def send_password_reset_email(uow: UnitOfWork, message: OutboxMessage) -> None:
        use_case = get_send_password_reset_email_use_case(uow, email_sender, settings)
        await use_case(UserId(message.aggregate_id))

    return {SendPasswordResetEmail.__name__: send_password_reset_email}
