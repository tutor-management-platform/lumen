from lumen.core.db.uow import UnitOfWork
from lumen.core.email import EmailSender
from lumen.core.errors import ExternalServiceError
from lumen.student.application.dto.invitation import IssuedInvitation
from lumen.student.domain.interfaces.repositories import StudentInvitationRepository


class SendInvitationEmailUseCase:
    def __init__(
        self,
        uow: UnitOfWork,
        invitation_repo: StudentInvitationRepository,
        email_sender: EmailSender,
    ) -> None:
        self.uow = uow
        self.invitation_repo = invitation_repo
        self.email_sender = email_sender

    async def __call__(self, issued: IssuedInvitation) -> None:
        invitation = await self.invitation_repo.get_by_id(issued.invitation.id)
        if (
            invitation is None
            or not invitation.is_open
            or invitation.token_hash != issued.invitation.token_hash
        ):
            return

        try:
            await self.email_sender.send(issued.message)
        except ExternalServiceError:
            invitation.mark_send_failed()
        else:
            invitation.mark_sent()

        await self.invitation_repo.update(invitation)
        await self.uow.commit()
