from lumen.core.errors import AccessDeniedError
from lumen.core.schemas.pagination import PageRequest, PageResponse
from lumen.homework.domain.entities.homework import Homework
from lumen.homework.domain.enums import HomeworkStatus
from lumen.homework.domain.repositories import HomeworkRepository
from lumen.identity.domain.enums import Role
from lumen.identity.domain.interfaces.security import AccessClaims
from lumen.shared.domain.ids import WorkspaceId
from lumen.workspace.domain.interfaces.repositories.workspace_repo import WorkspaceRepository


class GetHomeworksUseCase:
    def __init__(
        self, homework_repo: HomeworkRepository, workspace_repo: WorkspaceRepository
    ) -> None:
        self.homework_repo = homework_repo
        self.workspace_repo = workspace_repo

    async def __call__(
        self,
        claims: AccessClaims,
        workspace_id: WorkspaceId | None,
        status: HomeworkStatus | None,
        page: PageRequest,
    ) -> PageResponse[Homework]:
        workspace_ids: list[WorkspaceId] = []

        if claims.role == Role.TUTOR:
            if workspace_id:
                workspace = await self.workspace_repo.get_by_id(workspace_id)
                if not workspace or workspace.tutor_id != claims.user_id:
                    raise AccessDeniedError("Workspace not found or not owned by tutor")
                workspace_ids = [workspace_id]
            else:
                workspaces = await self.workspace_repo.list_by_tutor(claims.user_id, None, 1000, 0)
                workspace_ids = [w.id for w in workspaces]

            if not workspace_ids:
                return PageResponse.of([], page, 0)

            return await self.homework_repo.get_all(workspace_ids, status, page)

        elif claims.role == Role.STUDENT:
            if workspace_id:
                return await self.homework_repo.get_all_for_student(
                    claims.user_id, workspace_id, status, page
                )
            else:
                return await self.homework_repo.get_all_for_student(
                    claims.user_id, None, status, page
                )
        else:
            raise AccessDeniedError("Role not allowed to view homeworks")
