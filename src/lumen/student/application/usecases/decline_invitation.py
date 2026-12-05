from lumen.core.db.uow import UnitOfWork
from lumen.core.errors import ResourceNotFoundError
from lumen.student.domain.entities import hash_token
from lumen.student.domain.interfaces.repositories import StudentInvitationRepository


class DeclineInvitationUseCase:
    def __init__(self, uow: UnitOfWork, invitation_repo: StudentInvitationRepository) -> None:
        self.uow = uow
        self.invitation_repo = invitation_repo

    async def __call__(self, token: str) -> None:
        invitation = await self.invitation_repo.get_by_token_hash(hash_token(token))
        if invitation is None:
            raise ResourceNotFoundError("StudentInvitation", "token")

        invitation.decline()
        await self.invitation_repo.update(invitation)
        await self.uow.commit()
