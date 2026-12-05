from lumen.core.db.uow import UnitOfWork
from lumen.core.errors import ResourceNotFoundError
from lumen.identity.domain.interfaces.repositories import UserRepository
from lumen.shared.domain.ids import StudentInvitationId, UserId
from lumen.student.application.dto.invitation import IssuedInvitation
from lumen.student.application.emails import issue_invitation_email
from lumen.student.domain.interfaces.repositories import StudentInvitationRepository


class ResendInvitationUseCase:
    def __init__(
        self,
        uow: UnitOfWork,
        invitation_repo: StudentInvitationRepository,
        user_repo: UserRepository,
        frontend_url: str,
    ) -> None:
        self.uow = uow
        self.invitation_repo = invitation_repo
        self.user_repo = user_repo
        self.frontend_url = frontend_url

    async def __call__(
        self, tutor_id: UserId, invitation_id: StudentInvitationId
    ) -> IssuedInvitation:
        invitation = await self.invitation_repo.get_by_id(invitation_id)
        if invitation is None or invitation.tutor_id != tutor_id:
            raise ResourceNotFoundError("StudentInvitation", invitation_id)

        tutor = await self.user_repo.get_by_id(tutor_id)
        if tutor is None:
            raise ResourceNotFoundError("User", tutor_id)

        token = invitation.reissue()
        await self.invitation_repo.update(invitation)
        await self.uow.commit()

        message = issue_invitation_email(invitation, token, tutor.full_name, self.frontend_url)
        return IssuedInvitation(invitation=invitation, message=message)
