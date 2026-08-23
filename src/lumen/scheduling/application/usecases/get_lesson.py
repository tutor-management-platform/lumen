from lumen.core.errors import ResourceNotFoundError
from lumen.scheduling.domain.entities import Lesson
from lumen.scheduling.domain.interfaces.repositories import LessonRepository
from lumen.shared.domain.ids import LessonId, UserId


class GetLessonUseCase:
    def __init__(self, lesson_repo: LessonRepository) -> None:
        self.lesson_repo = lesson_repo

    async def __call__(self, tutor_id: UserId, lesson_id: LessonId) -> Lesson:
        lesson = await self.lesson_repo.get_by_id(lesson_id)
        if lesson is None or lesson.tutor_id != tutor_id:
            raise ResourceNotFoundError("Lesson", lesson_id)

        return lesson
