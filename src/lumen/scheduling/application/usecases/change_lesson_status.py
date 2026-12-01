from lumen.core.db.uow import UnitOfWork
from lumen.core.errors import ResourceNotFoundError
from lumen.scheduling.application.dto import ChangeLessonStatusCommand
from lumen.scheduling.domain.entities import Lesson
from lumen.scheduling.domain.interfaces.repositories import LessonRepository
from lumen.shared.domain.ids import LessonId, UserId


class ChangeLessonStatusUseCase:
    def __init__(self, uow: UnitOfWork, lesson_repo: LessonRepository) -> None:
        self.uow = uow
        self.lesson_repo = lesson_repo

    async def __call__(
        self, tutor_id: UserId, lesson_id: LessonId, command: ChangeLessonStatusCommand
    ) -> Lesson:
        lesson = await self.lesson_repo.get_by_id(lesson_id)
        if lesson is None or lesson.tutor_id != tutor_id:
            raise ResourceNotFoundError("Lesson", lesson_id)

        lesson.change_status(command.status, command.chargeable)
        await self.lesson_repo.update(lesson)
        await self.uow.commit()

        return lesson
