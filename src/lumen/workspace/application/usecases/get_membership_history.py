from lumen.shared.domain.ids import UserId
from lumen.workspace.domain.entities import WorkspaceMembership
from lumen.workspace.domain.interfaces.repositories import WorkspaceMembershipRepository


class GetMembershipHistoryUseCase:
    def __init__(self, membership_repo: WorkspaceMembershipRepository) -> None:
        self.membership_repo = membership_repo

    async def __call__(self, tutor_id: UserId) -> list[WorkspaceMembership]:
        return await self.membership_repo.list_by_tutor(tutor_id)
