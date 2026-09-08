from lumen.core.db.uow import UnitOfWork
from lumen.core.errors import AccessDeniedError
from lumen.core.schemas.pagination import PageRequest, PageResponse
from lumen.homework.domain.entities.homework import Homework
from lumen.homework.domain.enums import HomeworkStatus
from lumen.homework.domain.repositories import HomeworkRepository
from lumen.identity.domain.enums import Role
from lumen.identity.domain.interfaces.security import AccessClaims
from lumen.shared.domain.ids import WorkspaceId


class GetHomeworksUseCase:
    def __init__(self, uow: UnitOfWork, homework_repo: HomeworkRepository) -> None:
        self.uow = uow
        self.homework_repo = homework_repo

    async def __call__(
        self, claims: AccessClaims, workspace_id: WorkspaceId | None, status: HomeworkStatus | None, page: PageRequest
    ) -> PageResponse[Homework]:
        if claims.role == Role.TUTOR:
            return await self.homework_repo.get_all(claims.user_id, workspace_id, status, page)
        elif claims.role == Role.STUDENT:
            return await self.homework_repo.get_all_for_student(claims.user_id, workspace_id, status, page)
        else:
            raise AccessDeniedError("Role not allowed to view homeworks")
