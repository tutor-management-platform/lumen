from dataclasses import dataclass

from lumen.core.db.uow import UnitOfWork
from lumen.scheduling.application.calendar import LessonCalendarQueue
from lumen.scheduling.domain.ports import LessonRepository, LessonSeriesRepository
from lumen.shared.domain.ids import UserId, WorkspaceId
from lumen.shared.domain.mixins import utcnow
from lumen.shared.errors import InvalidStateError
from lumen.workspace.application.workspaces import (
    ArchiveWorkspaceUseCase,
    GetWorkspaceUseCase,
    WorkspaceService,
)


@dataclass(frozen=True, slots=True)
class WorkspaceLessonCount:
    upcoming: int
    blocking: int


@dataclass(frozen=True, slots=True)
class WorkspaceDeletion:
    blocking_lessons: int
    upcoming_lessons: int
    homeworks: int
    submissions: int


@dataclass(frozen=True, slots=True)
class WorkspaceLessonService:
    lesson_repo: LessonRepository
    series_repo: LessonSeriesRepository
    calendar_queue: LessonCalendarQueue

    async def count(self, tutor_id: UserId, workspace_id: WorkspaceId) -> WorkspaceLessonCount:
        now = utcnow()
        started = await self.lesson_repo.count_started(tutor_id, workspace_id, now)
        lessons = await self.lesson_repo.list_upcoming(tutor_id, workspace_id, now)
        charged = sum(lesson.is_chargeable_at(now) for lesson in lessons)
        return WorkspaceLessonCount(upcoming=len(lessons) - charged, blocking=started + charged)

    async def delete_upcoming(self, tutor_id: UserId, workspace_id: WorkspaceId) -> None:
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


@dataclass(frozen=True, slots=True)
class CountUpcomingLessonsUseCase:
    get_workspace: GetWorkspaceUseCase
    lesson_service: WorkspaceLessonService

    async def __call__(self, tutor_id: UserId, workspace_id: WorkspaceId) -> int:
        await self.get_workspace(tutor_id, workspace_id)
        return (await self.lesson_service.count(tutor_id, workspace_id)).upcoming


@dataclass(frozen=True, slots=True)
class ArchiveWorkspaceWithLessonsUseCase:
    lesson_service: WorkspaceLessonService
    archive_workspace: ArchiveWorkspaceUseCase

    async def __call__(self, tutor_id: UserId, workspace_id: WorkspaceId) -> None:
        await self.lesson_service.delete_upcoming(tutor_id, workspace_id)
        await self.archive_workspace(tutor_id, workspace_id)


@dataclass(frozen=True, slots=True)
class GetWorkspaceDeletionUseCase:
    workspace_service: WorkspaceService
    lesson_service: WorkspaceLessonService

    async def __call__(self, tutor_id: UserId, workspace_id: WorkspaceId) -> WorkspaceDeletion:
        homework = await self.workspace_service.count_homework(tutor_id, workspace_id)
        lessons = await self.lesson_service.count(tutor_id, workspace_id)
        return WorkspaceDeletion(
            blocking_lessons=lessons.blocking,
            upcoming_lessons=lessons.upcoming,
            homeworks=homework.homeworks,
            submissions=homework.submissions,
        )


@dataclass(frozen=True, slots=True)
class DeleteWorkspaceUseCase:
    uow: UnitOfWork
    lesson_service: WorkspaceLessonService
    workspace_service: WorkspaceService

    async def __call__(self, tutor_id: UserId, workspace_id: WorkspaceId) -> None:
        if (await self.lesson_service.count(tutor_id, workspace_id)).blocking:
            raise InvalidStateError("Workspace has lessons that have started or are charged")

        await self.lesson_service.delete_upcoming(tutor_id, workspace_id)
        await self.workspace_service.delete(tutor_id, workspace_id)
        await self.uow.commit()
