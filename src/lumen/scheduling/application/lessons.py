from dataclasses import dataclass
from datetime import datetime, timedelta

from pydantic import MISSING, AwareDatetime, BaseModel, ConfigDict, Field

from lumen.core.db.uow import UnitOfWork
from lumen.identity.application.users import GetTutorProfileUseCase
from lumen.scheduling.application.calendar import LessonCalendarQueue
from lumen.scheduling.domain.lesson import Lesson, LessonDetails, LessonStatus
from lumen.scheduling.domain.ports import LessonRepository, LessonSeriesRepository
from lumen.shared.domain.ids import LessonId, UserId, WorkspaceId
from lumen.shared.domain.value_objects import Money
from lumen.shared.errors import InvalidInputError
from lumen.workspace.application.workspaces import GetWorkspaceUseCase

MAX_RANGE = timedelta(days=62)


class CreateLessonCommand(BaseModel):
    model_config = ConfigDict(extra="forbid")

    scheduled_start: AwareDatetime
    details: LessonDetails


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


async def with_price(
    tutor_id: UserId,
    details: LessonDetails,
    get_workspace: GetWorkspaceUseCase,
    get_profile: GetTutorProfileUseCase,
) -> LessonDetails:
    price = details.price
    if details.workspace_id is not None:
        workspace = await get_workspace(tutor_id, details.workspace_id)
        price = price or workspace.lesson_price
    if price is None:
        profile = await get_profile(tutor_id)
        price = profile.default_lesson_price if profile else None
    return details.model_copy(update={"price": price})


def sent_or[T](sent: T | MISSING, current: T) -> T:
    return current if sent is MISSING else sent


def merge_details(details: LessonDetails, command: UpdateLessonFields) -> LessonDetails:
    return LessonDetails(
        workspace_id=sent_or(command.workspace_id, details.workspace_id),
        title=sent_or(command.title, details.title),
        description=sent_or(command.description, details.description),
        meeting_url=sent_or(command.meeting_url, details.meeting_url),
        duration_minutes=sent_or(command.duration_minutes, details.duration_minutes),
        price=sent_or(command.price, details.price),
    )


@dataclass(frozen=True, slots=True)
class CreateLessonUseCase:
    uow: UnitOfWork
    lesson_repo: LessonRepository
    calendar_queue: LessonCalendarQueue
    get_workspace: GetWorkspaceUseCase
    get_profile: GetTutorProfileUseCase

    async def __call__(self, tutor_id: UserId, command: CreateLessonCommand) -> Lesson:
        lesson = Lesson(
            tutor_id=tutor_id,
            scheduled_start=command.scheduled_start,
            details=await with_price(
                tutor_id, command.details, self.get_workspace, self.get_profile
            ),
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
        lesson = await self.lesson_repo.get_for_tutor(tutor_id, lesson_id)

        if command.workspace_id is not MISSING and command.workspace_id is not None:
            await self.get_workspace(tutor_id, command.workspace_id)

        lesson.update(
            sent_or(command.scheduled_start, lesson.scheduled_start),
            merge_details(lesson.details, command),
        )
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

    async def __call__(
        self, tutor_id: UserId, lesson_id: LessonId, command: ChangeLessonStatusCommand
    ) -> Lesson:
        lesson = await self.lesson_repo.get_for_tutor(tutor_id, lesson_id)

        lesson.change_status(command.status, command.chargeable)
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
