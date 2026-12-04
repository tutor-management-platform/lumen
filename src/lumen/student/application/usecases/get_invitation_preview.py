from lumen.core.errors import ResourceNotFoundError
from lumen.identity.application.dto.user import UserSummary
from lumen.identity.domain.interfaces.repositories import UserRepository
from lumen.student.application.dto.invitation import InvitationPreview
from lumen.student.domain.entities import hash_token
from lumen.student.domain.interfaces.repositories import StudentInvitationRepository


class GetInvitationPreviewUseCase:
    def __init__(
        self, invitation_repo: StudentInvitationRepository, user_repo: UserRepository
    ) -> None:
        self.invitation_repo = invitation_repo
        self.user_repo = user_repo

    async def __call__(self, token: str) -> InvitationPreview:
        invitation = await self.invitation_repo.get_by_token_hash(hash_token(token))
        if invitation is None:
            raise ResourceNotFoundError("StudentInvitation", "token")

        tutor = await self.user_repo.get_by_id(invitation.tutor_id)
        if tutor is None:
            raise ResourceNotFoundError("StudentInvitation", "token")

        return InvitationPreview(invitation=invitation, tutor=UserSummary.of(tutor))
