import logging

from lumen.core.db.uow import UnitOfWork
from lumen.core.errors import ResourceNotFoundError, StorageUnavailableError
from lumen.core.storage import FileStorage
from lumen.shared.domain.ids import HomeworkId, UserId
from lumen.workspace.domain.interfaces.repositories.homework_repo import HomeworkRepository
from lumen.workspace.domain.interfaces.repositories.workspace_repo import WorkspaceRepository

log = logging.getLogger(__name__)


class DeleteHomeworkUseCase:
    def __init__(
        self,
        homework_repo: HomeworkRepository,
        workspace_repo: WorkspaceRepository,
        uow: UnitOfWork,
        storage: FileStorage,
    ) -> None:
        self.homework_repo = homework_repo
        self.workspace_repo = workspace_repo
        self.uow = uow
        self.storage = storage

    async def __call__(self, tutor_id: UserId, homework_id: HomeworkId) -> None:
        homework = await self.homework_repo.get_by_id(homework_id)
        if not homework:
            raise ResourceNotFoundError("Homework not found", identifier=str(homework_id))

        workspace = await self.workspace_repo.get_by_id(homework.workspace_id)
        if not workspace or workspace.tutor_id != tutor_id:
            raise ResourceNotFoundError("Homework not found", identifier=str(homework_id))

        await self.homework_repo.delete(homework.id)
        await self.uow.commit()

        prefix = f"homeworks/{homework.id}"
        try:
            for key in await self.storage.list_object_keys(prefix):
                await self.storage.delete_object(key)
        except StorageUnavailableError:
            log.warning("Left files of a deleted homework in storage under %s", prefix)
