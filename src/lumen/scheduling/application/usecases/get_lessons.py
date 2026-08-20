from datetime import datetime, timedelta

from lumen.core.errors import InvalidInputError
from lumen.scheduling.domain.entities import Lesson, LessonStatus
from lumen.scheduling.domain.interfaces.repositories import LessonRepository
from lumen.shared.domain.ids import UserId, WorkspaceId

MAX_RANGE = timedelta(days=62)


class GetLessonsUseCase:
    def __init__(self, lesson_repo: LessonRepository) -> None:
        self.lesson_repo = lesson_repo

    async def __call__(
        self,
        tutor_id: UserId,
        start: datetime,
        end: datetime,
        status: LessonStatus | None = None,
        workspace_id: WorkspaceId | None = None,
    ) -> list[Lesson]:
        if start >= end:
            raise InvalidInputError("Range start must be before its end")
        if end - start > MAX_RANGE:
            raise InvalidInputError(f"Range must not exceed {MAX_RANGE.days} days")

        return await self.lesson_repo.list_in_range(tutor_id, start, end, status, workspace_id)
