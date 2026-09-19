from lumen.core.db.uow import UnitOfWork
from lumen.core.errors import AccessDeniedError
from lumen.workspace.application.dto.homework import CreateHomeworkCommand
from lumen.workspace.domain.entities.homework import Homework
from lumen.workspace.domain.interfaces.repositories.homework_repo import HomeworkRepository
from lumen.shared.domain.ids import UserId
from lumen.workspace.domain.interfaces.repositories.workspace_repo import WorkspaceRepository


class CreateHomeworkUseCase:
    def __init__(
        self,
        homework_repo: HomeworkRepository,
        workspace_repo: WorkspaceRepository,
        uow: UnitOfWork,
    ) -> None:
        self.homework_repo = homework_repo
        self.workspace_repo = workspace_repo
        self.uow = uow

    async def __call__(self, tutor_id: UserId, command: CreateHomeworkCommand) -> Homework:

        workspace = await self.workspace_repo.get_by_id(command.workspace_id)
        if not workspace or workspace.tutor_id != tutor_id:
            raise AccessDeniedError("Workspace not found or doesn't belong to the tutor")

        homework = Homework(
            workspace_id=command.workspace_id,
            title=command.title,
            description=command.description,
            due_date=command.due_date,
            status=command.status,
        )

        await self.homework_repo.save(homework)
        await self.uow.commit()

        return homework
