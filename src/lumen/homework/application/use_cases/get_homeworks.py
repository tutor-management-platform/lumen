from lumen.core.db.uow import UnitOfWork
from lumen.core.schemas.pagination import PageRequest, PageResponse
from lumen.homework.domain.entities.homework import Homework
from lumen.homework.domain.enums import HomeworkStatus
from lumen.homework.domain.repositories import HomeworkRepository
from lumen.shared.domain.ids import UserId


class GetHomeworksUseCase:
    def __init__(self, uow: UnitOfWork, homework_repo: HomeworkRepository) -> None:
        self.uow = uow
        self.homework_repo = homework_repo

    async def __call__(
        self, tutor_id: UserId, status: HomeworkStatus | None, page: PageRequest
    ) -> PageResponse[Homework]:
        async with self.uow:
            return await self.homework_repo.get_all(tutor_id, status, page)
