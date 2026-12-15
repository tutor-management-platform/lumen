from lumen.core.config import Settings
from lumen.core.db.uow import UnitOfWork
from lumen.core.email import EmailSender
from lumen.identity.presentation.api.dependencies import get_user_repository
from lumen.student.application.usecases import SendInvitationEmailUseCase
from lumen.student.presentation.api.dependencies import get_invitation_repository


def get_send_invitation_email_use_case(
    uow: UnitOfWork, email_sender: EmailSender, settings: Settings
) -> SendInvitationEmailUseCase:
    return SendInvitationEmailUseCase(
        uow,
        get_invitation_repository(uow.session),
        get_user_repository(uow.session),
        email_sender,
        settings.frontend_url,
    )
