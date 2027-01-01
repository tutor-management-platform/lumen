from dataclasses import dataclass
from datetime import datetime, timedelta

from pydantic import MISSING, AwareDatetime, BaseModel, ConfigDict, Field

from lumen.core.db.uow import UnitOfWork
from lumen.identity.application.users import GetTutorProfileUseCase
from lumen.scheduling.application.calendar import LessonCalendarQueue
from lumen.scheduling.domain.lesson import Lesson, LessonStatus
from lumen.scheduling.domain.ports import LessonRepository, LessonSeriesRepository
from lumen.shared.domain.ids import LessonId, UserId, WorkspaceId
from lumen.shared.domain.mixins import utcnow
from lumen.shared.domain.value_objects import Money
from lumen.shared.errors import InvalidInputError
from lumen.workspace.application.workspaces import GetWorkspaceUseCase

MAX_RANGE = timedelta(days=62)


class LessonFields(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)

    workspace_id: WorkspaceId | None = None
    title: str | None = Field(default=None, min_length=1, max_length=255)
    description: str | None = None
    meeting_url: str | None = None
    duration_minutes: int = Field(gt=0)
    price: Money | None = None


class CreateLessonCommand(LessonFields):
    scheduled_start: AwareDatetime


class UpdateLessonFields(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)

    workspace_id: WorkspaceId | MISSING | None = MISSING
    title: str | MISSING | None = Field(default=MISSING, min_length=1, max_length=255)
    description: str | MISSING | None = MISSING
    meeting_url: str | MISSING | None = MISSING
    duration_minutes: int | MISSING = Field(default=MISSING, gt=0)
    price: Money | MISSING | None = MISSING


class UpdateLessonCommand(UpdateLessonFields):
    scheduled_start: AwareDatetime | MISSING = MISSING


class ChangeLessonStatusCommand(BaseModel):
    model_config = ConfigDict(extra="forbid")

    status: LessonStatus
    chargeable: bool = False


async def resolve_price(
    tutor_id: UserId,
    fields: LessonFields,
    get_workspace: GetWorkspaceUseCase,
    get_profile: GetTutorProfileUseCase,
) -> Money | None:
    price = fields.price
    if fields.workspace_id is not None:
        workspace = await get_workspace(tutor_id, fields.workspace_id)
        workspace.ensure_active()
        price = price or workspace.lesson_price
    if price is None:
        profile = await get_profile(tutor_id)
        price = profile.default_lesson_price if profile else None
    return price


def sent_or[T](sent: T | MISSING, current: T) -> T:
    return current if sent is MISSING else sent


async def ensure_active_workspace(
    tutor_id: UserId, workspace_id: WorkspaceId | None, get_workspace: GetWorkspaceUseCase
) -> None:
    if workspace_id is not None:
        workspace = await get_workspace(tutor_id, workspace_id)
        workspace.ensure_active()


def apply_changes(lesson: Lesson, command: UpdateLessonCommand) -> None:
    lesson.update(
        workspace_id=sent_or(command.workspace_id, lesson.workspace_id),
        title=sent_or(command.title, lesson.title),
        description=sent_or(command.description, lesson.description),
        meeting_url=sent_or(command.meeting_url, lesson.meeting_url),
        scheduled_start=sent_or(command.scheduled_start, lesson.scheduled_start),
        duration_minutes=sent_or(command.duration_minutes, lesson.duration_minutes),
        price=sent_or(command.price, lesson.price),
    )


@dataclass(frozen=True, slots=True)
class CreateLessonUseCase:
    uow: UnitOfWork
    lesson_repo: LessonRepository
    calendar_queue: LessonCalendarQueue
    get_workspace: GetWorkspaceUseCase
    get_profile: GetTutorProfileUseCase

    async def __call__(self, tutor_id: UserId, command: CreateLessonCommand) -> Lesson:
        price = await resolve_price(tutor_id, command, self.get_workspace, self.get_profile)
        lesson = Lesson(
            tutor_id=tutor_id,
            workspace_id=command.workspace_id,
            title=command.title,
            description=command.description,
            meeting_url=command.meeting_url,
            scheduled_start=command.scheduled_start,
            duration_minutes=command.duration_minutes,
            price=price,
        )
        await self.lesson_repo.create(lesson)
        await self.calendar_queue.enqueue_lesson(lesson)
        await self.uow.commit()

        return lesson


@dataclass(frozen=True, slots=True)
class UpdateLessonUseCase:
    uow: UnitOfWork
    lesson_repo: LessonRepository
    calendar_queue: LessonCalendarQueue
    get_workspace: GetWorkspaceUseCase

    async def __call__(
        self, tutor_id: UserId, lesson_id: LessonId, command: UpdateLessonCommand
    ) -> Lesson:
        lesson = await self.lesson_repo.get_for_tutor(tutor_id, lesson_id, for_update=True)
        workspace_id, scheduled_start = lesson.workspace_id, lesson.scheduled_start

        apply_changes(lesson, command)
        moves_ahead = lesson.scheduled_start != scheduled_start and not lesson.has_started(utcnow())
        if lesson.workspace_id != workspace_id or moves_ahead:
            await ensure_active_workspace(tutor_id, lesson.workspace_id, self.get_workspace)

        lesson.mark_as_series_exception()
        await self.lesson_repo.update(lesson)
        await self.calendar_queue.enqueue_lesson(lesson)
        await self.uow.commit()

        return lesson


@dataclass(frozen=True, slots=True)
class ChangeLessonStatusUseCase:
    uow: UnitOfWork
    lesson_repo: LessonRepository
    calendar_queue: LessonCalendarQueue
    get_workspace: GetWorkspaceUseCase

    async def __call__(
        self, tutor_id: UserId, lesson_id: LessonId, command: ChangeLessonStatusCommand
    ) -> Lesson:
        lesson = await self.lesson_repo.get_for_tutor(tutor_id, lesson_id, for_update=True)

        lesson.change_status(command.status, command.chargeable)
        if lesson.status is LessonStatus.SCHEDULED and not lesson.has_started(utcnow()):
            await ensure_active_workspace(tutor_id, lesson.workspace_id, self.get_workspace)

        await self.lesson_repo.update(lesson)
        await self.calendar_queue.enqueue_lesson(lesson)
        await self.uow.commit()

        return lesson


@dataclass(frozen=True, slots=True)
class DeleteLessonUseCase:
    uow: UnitOfWork
    lesson_repo: LessonRepository
    series_repo: LessonSeriesRepository
    calendar_queue: LessonCalendarQueue

    async def __call__(self, tutor_id: UserId, lesson_id: LessonId) -> None:
        lesson = await self.lesson_repo.get_for_tutor(tutor_id, lesson_id)

        if lesson.series_id is None:
            await self.lesson_repo.delete(lesson_id)
        else:
            await self.series_repo.get_for_update(tutor_id, lesson.series_id)
            await self.lesson_repo.delete(lesson_id)
            await self.series_repo.delete_if_empty(lesson.series_id)
        await self.calendar_queue.enqueue_lesson(lesson)
        await self.uow.commit()


@dataclass(frozen=True, slots=True)
class GetLessonUseCase:
    lesson_repo: LessonRepository

    async def __call__(self, tutor_id: UserId, lesson_id: LessonId) -> Lesson:
        return await self.lesson_repo.get_for_tutor(tutor_id, lesson_id)


@dataclass(frozen=True, slots=True)
class GetLessonsUseCase:
    lesson_repo: LessonRepository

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
