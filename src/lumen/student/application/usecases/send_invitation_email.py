from lumen.core.db.uow import UnitOfWork
from lumen.core.email import EmailSender
from lumen.core.errors import ExternalServiceError
from lumen.identity.domain.interfaces.repositories import UserRepository
from lumen.shared.domain.ids import StudentInvitationId
from lumen.student.application.emails import issue_invitation_email
from lumen.student.domain.interfaces.repositories import StudentInvitationRepository


class SendInvitationEmailUseCase:
    def __init__(
        self,
        uow: UnitOfWork,
        invitation_repo: StudentInvitationRepository,
        user_repo: UserRepository,
        email_sender: EmailSender,
        frontend_url: str,
    ) -> None:
        self.uow = uow
        self.invitation_repo = invitation_repo
        self.user_repo = user_repo
        self.email_sender = email_sender
        self.frontend_url = frontend_url

    async def __call__(self, invitation_id: StudentInvitationId, last_attempt: bool) -> None:
        invitation = await self.invitation_repo.get_by_id(invitation_id)
        if invitation is None or not invitation.is_open:
            return

        tutor = await self.user_repo.get_by_id(invitation.tutor_id)
        if tutor is None:
            return

        token = invitation.new_link()
        message = issue_invitation_email(invitation, token, tutor.full_name, self.frontend_url)
        try:
            await self.email_sender.send(message)
        except ExternalServiceError:
            if last_attempt:
                invitation.mark_send_failed()
                await self.invitation_repo.update(invitation)
                await self.uow.commit()
            raise

        invitation.mark_sent()
        await self.invitation_repo.update(invitation)
        await self.uow.commit()
