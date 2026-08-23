from lumen.core.db.uow import UnitOfWork
from lumen.core.errors import ResourceNotFoundError
from lumen.scheduling.domain.interfaces.repositories import LessonRepository
from lumen.shared.domain.ids import LessonId, UserId


class DeleteLessonUseCase:
    def __init__(self, uow: UnitOfWork, lesson_repo: LessonRepository) -> None:
        self.uow = uow
        self.lesson_repo = lesson_repo

    async def __call__(self, tutor_id: UserId, lesson_id: LessonId) -> None:
        lesson = await self.lesson_repo.get_by_id(lesson_id)
        if lesson is None or lesson.tutor_id != tutor_id:
            raise ResourceNotFoundError("Lesson", lesson_id)

        await self.lesson_repo.delete(lesson_id)
        await self.uow.commit()
