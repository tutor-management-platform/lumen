from lumen.core.db.uow import UnitOfWork
from lumen.core.errors import ResourceNotFoundError
from lumen.shared.domain.ids import StudentInvitationId, UserId
from lumen.student.domain.interfaces.repositories import StudentInvitationRepository


class RevokeInvitationUseCase:
    def __init__(self, uow: UnitOfWork, invitation_repo: StudentInvitationRepository) -> None:
        self.uow = uow
        self.invitation_repo = invitation_repo

    async def __call__(self, tutor_id: UserId, invitation_id: StudentInvitationId) -> None:
        invitation = await self.invitation_repo.get_by_id(invitation_id)
        if invitation is None or invitation.tutor_id != tutor_id:
            raise ResourceNotFoundError("StudentInvitation", invitation_id)

        invitation.revoke()
        await self.invitation_repo.update(invitation)
        await self.uow.commit()
