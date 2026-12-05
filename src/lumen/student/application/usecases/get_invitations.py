from lumen.core.schemas.pagination import PageRequest, PageResponse
from lumen.shared.domain.ids import UserId
from lumen.student.domain.entities import StudentInvitation
from lumen.student.domain.enums import InvitationStatus
from lumen.student.domain.interfaces.repositories import StudentInvitationRepository


class GetInvitationsUseCase:
    def __init__(self, invitation_repo: StudentInvitationRepository) -> None:
        self.invitation_repo = invitation_repo

    async def __call__(
        self, tutor_id: UserId, status: InvitationStatus | None, page_request: PageRequest
    ) -> PageResponse[StudentInvitation]:
        total = await self.invitation_repo.count_by_tutor(tutor_id, status)
        invitations = await self.invitation_repo.list_by_tutor(
            tutor_id, status, page_request.limit, page_request.offset
        )
        return PageResponse.of(invitations, page_request, total)
