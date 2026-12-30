from dataclasses import dataclass

from lumen.scheduling.application.calendar import LessonCalendarQueue
from lumen.scheduling.domain.ports import LessonRepository, LessonSeriesRepository
from lumen.shared.domain.ids import UserId, WorkspaceId
from lumen.shared.domain.mixins import utcnow
from lumen.workspace.application.workspaces import ArchiveWorkspaceUseCase, GetWorkspaceUseCase


@dataclass(frozen=True, slots=True)
class CountUpcomingLessonsUseCase:
    lesson_repo: LessonRepository
    get_workspace: GetWorkspaceUseCase

    async def __call__(self, tutor_id: UserId, workspace_id: WorkspaceId) -> int:
        await self.get_workspace(tutor_id, workspace_id)
        now = utcnow()
        lessons = await self.lesson_repo.list_upcoming(tutor_id, workspace_id, now)
        return sum(not lesson.is_chargeable_at(now) for lesson in lessons)


@dataclass(frozen=True, slots=True)
class ArchiveWorkspaceWithLessonsUseCase:
    lesson_repo: LessonRepository
    series_repo: LessonSeriesRepository
    calendar_queue: LessonCalendarQueue
    archive_workspace: ArchiveWorkspaceUseCase

    async def __call__(self, tutor_id: UserId, workspace_id: WorkspaceId) -> None:
        now = utcnow()
        all_series = await self.series_repo.list_upcoming_for_update(tutor_id, workspace_id, now)
        lessons = await self.lesson_repo.list_upcoming(tutor_id, workspace_id, now, for_update=True)
        charged_lessons = [lesson for lesson in lessons if lesson.is_chargeable_at(now)]
        deleted_lessons = [lesson for lesson in lessons if not lesson.is_chargeable_at(now)]

        await self.lesson_repo.delete_many([lesson.id for lesson in deleted_lessons])
        for series in all_series:
            if series.template.workspace_id == workspace_id:
                series.end(charged_lessons, now)
                await self.series_repo.update(series)
            await self.series_repo.delete_if_empty(series.id)
        await self.calendar_queue.enqueue(
            tutor_id,
            lesson_ids=[lesson.id for lesson in deleted_lessons if not lesson.follows_series],
            series_ids=[series.id for series in all_series],
        )
        await self.archive_workspace(tutor_id, workspace_id)
