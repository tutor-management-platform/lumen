from lumen.core.db.uow import UnitOfWork
from lumen.core.errors import NotFoundError
from lumen.homework.application.dto import UpdateHomeworkCommand
from lumen.homework.domain.repositories import HomeworkRepository
from lumen.shared.domain.ids import HomeworkId, UserId


class UpdateHomeworkUseCase:
    def __init__(
        self,
        homework_repo: HomeworkRepository,
        uow: UnitOfWork,
    ) -> None:
        self.homework_repo = homework_repo
        self.uow = uow

    async def __call__(
        self, tutor_id: UserId, homework_id: HomeworkId, command: UpdateHomeworkCommand
    ) -> None:
        async with self.uow:
            homework = await self.homework_repo.get_by_id(tutor_id, homework_id)
            if not homework:
                raise NotFoundError("Homework not found")

            homework.update(
                title=command.title,
                description=command.description,
                due_date=command.due_date,
                status=command.status,
            )

            await self.homework_repo.update(homework)
            await self.uow.commit()
