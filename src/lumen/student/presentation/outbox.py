from lumen.core.config import Settings
from lumen.core.db.uow import UnitOfWork
from lumen.core.email import EmailSender
from lumen.core.outbox import OutboxHandler, OutboxMessage
from lumen.identity.presentation import get_user_repository, get_user_summary_use_case
from lumen.shared.domain.ids import StudentInvitationId
from lumen.student.application.invitations import SendInvitationEmail, SendInvitationEmailUseCase
from lumen.student.presentation.dependencies import get_invitation_repository


def get_send_invitation_email_use_case(
    uow: UnitOfWork, email_sender: EmailSender, settings: Settings
) -> SendInvitationEmailUseCase:
    return SendInvitationEmailUseCase(
        uow,
        get_invitation_repository(uow.session),
        get_user_summary_use_case(get_user_repository(uow.session)),
        email_sender,
        settings.frontend_url,
    )


def outbox_handlers(email_sender: EmailSender, settings: Settings) -> dict[str, OutboxHandler]:
    async def send_invitation_email(uow: UnitOfWork, message: OutboxMessage) -> None:
        use_case = get_send_invitation_email_use_case(uow, email_sender, settings)
        await use_case(StudentInvitationId(message.aggregate_id), message.is_last_attempt)

    return {SendInvitationEmail.__name__: send_invitation_email}
