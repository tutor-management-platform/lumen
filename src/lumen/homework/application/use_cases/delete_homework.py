from lumen.core.db.uow import UnitOfWork
from lumen.core.errors import NotFoundError
from lumen.homework.domain.repositories import HomeworkRepository
from lumen.shared.domain.ids import HomeworkId, UserId


class DeleteHomeworkUseCase:
    def __init__(
        self,
        homework_repo: HomeworkRepository,
        uow: UnitOfWork,
    ) -> None:
        self.homework_repo = homework_repo
        self.uow = uow

    async def __call__(self, tutor_id: UserId, homework_id: HomeworkId) -> None:
        async with self.uow:
            homework = await self.homework_repo.get_by_id(tutor_id, homework_id)
            if not homework:
                raise NotFoundError("Homework not found")

            await self.homework_repo.delete(homework.id)
            await self.uow.commit()
