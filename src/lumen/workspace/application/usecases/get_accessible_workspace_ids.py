from lumen.core.usecase import UseCase
from lumen.identity.domain.enums import Role
from lumen.identity.domain.interfaces.security import AccessClaims
from lumen.shared.domain.ids import TutorStudentId, UserId, WorkspaceId
from lumen.workspace.domain.interfaces.repositories import WorkspaceRepository


class GetAccessibleWorkspaceIdsUseCase:
    def __init__(
        self,
        workspace_repo: WorkspaceRepository,
        get_tutor_student_ids: UseCase[[UserId], list[TutorStudentId]],
    ) -> None:
        self.workspace_repo = workspace_repo
        self.get_tutor_student_ids = get_tutor_student_ids

    async def __call__(self, claims: AccessClaims) -> list[WorkspaceId]:
        if claims.role is Role.TUTOR:
            return await self.workspace_repo.get_workspace_ids_by_tutor(claims.user_id)
        tutor_student_ids = await self.get_tutor_student_ids(claims.user_id)
        return await self.workspace_repo.get_workspace_ids_by_members(tutor_student_ids)
