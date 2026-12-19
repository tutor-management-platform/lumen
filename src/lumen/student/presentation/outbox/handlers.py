from lumen.core.config import Settings
from lumen.core.db.uow import UnitOfWork
from lumen.core.email import EmailSender
from lumen.core.outbox import OutboxHandler, OutboxMessage
from lumen.shared.domain.ids import StudentInvitationId
from lumen.student.application.dto import SendInvitationEmail
from lumen.student.presentation.outbox.dependencies import get_send_invitation_email_use_case


def outbox_handlers(email_sender: EmailSender, settings: Settings) -> dict[str, OutboxHandler]:
    async def send_invitation_email(uow: UnitOfWork, message: OutboxMessage) -> None:
        use_case = get_send_invitation_email_use_case(uow, email_sender, settings)
        await use_case(StudentInvitationId(message.aggregate_id), message.is_last_attempt)

    return {SendInvitationEmail.__name__: send_invitation_email}
