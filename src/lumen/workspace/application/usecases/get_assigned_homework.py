from lumen.core.errors import ResourceNotFoundError
from lumen.shared.domain.ids import HomeworkId, UserId
from lumen.workspace.domain.entities.homework import Homework
from lumen.workspace.domain.interfaces.repositories import WorkspaceRepository
from lumen.workspace.domain.interfaces.repositories.homework_repo import HomeworkRepository


class GetAssignedHomeworkUseCase:
    def __init__(
        self, homework_repo: HomeworkRepository, workspace_repo: WorkspaceRepository
    ) -> None:
        self.homework_repo = homework_repo
        self.workspace_repo = workspace_repo

    async def __call__(self, student_id: UserId, homework_id: HomeworkId) -> Homework:
        homework = await self.homework_repo.get_by_id(homework_id)
        if homework is None or homework.workspace_id not in (
            await self.workspace_repo.get_workspace_ids_by_student(student_id)
        ):
            raise ResourceNotFoundError("Homework", homework_id)
        return homework
