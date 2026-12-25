from datetime import datetime, timedelta

from pydantic import AwareDatetime, BaseModel, ConfigDict, Field

from lumen.core.db.uow import UnitOfWork
from lumen.core.errors import InvalidInputError, ResourceNotFoundError
from lumen.core.usecase import UseCase
from lumen.identity.domain.entities import TutorProfile
from lumen.scheduling.application.calendar import LessonCalendarQueue
from lumen.scheduling.domain.lesson import Lesson, LessonStatus, MeetingPlatform
from lumen.scheduling.domain.ports import LessonRepository
from lumen.shared.domain.ids import LessonId, UserId, WorkspaceId
from lumen.shared.domain.value_objects import Money
from lumen.workspace.domain.workspace import Workspace

MAX_RANGE = timedelta(days=62)


class CreateLessonCommand(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)

    workspace_id: WorkspaceId | None = None
    title: str | None = Field(default=None, min_length=1, max_length=255)
    description: str | None = None
    meeting_url: str | None = None
    meeting_platform: MeetingPlatform | None = None
    meeting_id: str | None = Field(default=None, max_length=255)
    scheduled_start: AwareDatetime
    duration_minutes: int = Field(gt=0)
    price: Money | None = None


class UpdateLessonCommand(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)

    workspace_id: WorkspaceId | None = None
    title: str | None = Field(default=None, min_length=1, max_length=255)
    description: str | None = None
    meeting_url: str | None = None
    meeting_platform: MeetingPlatform | None = None
    meeting_id: str | None = Field(default=None, max_length=255)
    scheduled_start: AwareDatetime | None = None
    duration_minutes: int | None = Field(default=None, gt=0)
    price: Money | None = None


class ChangeLessonStatusCommand(BaseModel):
    model_config = ConfigDict(extra="forbid")

    status: LessonStatus
    chargeable: bool = False


class CreateLessonUseCase:
    def __init__(
        self,
        uow: UnitOfWork,
        lesson_repo: LessonRepository,
        calendar_queue: LessonCalendarQueue,
        get_workspace: UseCase[[UserId, WorkspaceId], Workspace],
        get_profile: UseCase[[UserId], TutorProfile | None],
    ) -> None:
        self.uow = uow
        self.lesson_repo = lesson_repo
        self.calendar_queue = calendar_queue
        self.get_workspace = get_workspace
        self.get_profile = get_profile

    async def __call__(self, tutor_id: UserId, command: CreateLessonCommand) -> Lesson:
        price = command.price
        if command.workspace_id is not None:
            workspace = await self.get_workspace(tutor_id, command.workspace_id)
            price = price or workspace.lesson_price
        if price is None:
            profile = await self.get_profile(tutor_id)
            price = profile.default_lesson_price if profile else None

        meeting_url = command.meeting_url or None
        lesson = Lesson(
            tutor_id=tutor_id,
            workspace_id=command.workspace_id,
            title=command.title,
            description=command.description,
            meeting_url=meeting_url,
            meeting_platform=command.meeting_platform if meeting_url else None,
            meeting_id=command.meeting_id if meeting_url else None,
            scheduled_start=command.scheduled_start,
            duration_minutes=command.duration_minutes,
            price=price,
        )
        await self.lesson_repo.create(lesson)
        await self.calendar_queue.enqueue(tutor_id, lesson.id)
        await self.uow.commit()

        return lesson


class UpdateLessonUseCase:
    def __init__(
        self,
        uow: UnitOfWork,
        lesson_repo: LessonRepository,
        calendar_queue: LessonCalendarQueue,
        get_workspace: UseCase[[UserId, WorkspaceId], Workspace],
    ) -> None:
        self.uow = uow
        self.lesson_repo = lesson_repo
        self.calendar_queue = calendar_queue
        self.get_workspace = get_workspace

    async def __call__(
        self, tutor_id: UserId, lesson_id: LessonId, command: UpdateLessonCommand
    ) -> Lesson:
        lesson = await self.lesson_repo.get_by_id(lesson_id)
        if lesson is None or lesson.tutor_id != tutor_id:
            raise ResourceNotFoundError("Lesson", lesson_id)

        if command.workspace_id is not None:
            await self.get_workspace(tutor_id, command.workspace_id)

        changes = {field: getattr(command, field) for field in command.model_fields_set}
        lesson.update(
            workspace_id=changes.get("workspace_id", lesson.workspace_id),
            title=changes.get("title", lesson.title),
            description=changes.get("description", lesson.description),
            meeting_url=changes.get("meeting_url", lesson.meeting_url),
            scheduled_start=command.scheduled_start or lesson.scheduled_start,
            duration_minutes=command.duration_minutes or lesson.duration_minutes,
            price=changes.get("price", lesson.price),
            meeting_platform=command.meeting_platform,
            meeting_id=command.meeting_id,
        )
        await self.lesson_repo.update(lesson)
        await self.calendar_queue.enqueue(tutor_id, lesson.id)
        await self.uow.commit()

        return lesson


class ChangeLessonStatusUseCase:
    def __init__(
        self,
        uow: UnitOfWork,
        lesson_repo: LessonRepository,
        calendar_queue: LessonCalendarQueue,
    ) -> None:
        self.uow = uow
        self.lesson_repo = lesson_repo
        self.calendar_queue = calendar_queue

    async def __call__(
        self, tutor_id: UserId, lesson_id: LessonId, command: ChangeLessonStatusCommand
    ) -> Lesson:
        lesson = await self.lesson_repo.get_by_id(lesson_id)
        if lesson is None or lesson.tutor_id != tutor_id:
            raise ResourceNotFoundError("Lesson", lesson_id)

        lesson.change_status(command.status, command.chargeable)
        await self.lesson_repo.update(lesson)
        await self.calendar_queue.enqueue(tutor_id, lesson.id)
        await self.uow.commit()

        return lesson


class DeleteLessonUseCase:
    def __init__(
        self,
        uow: UnitOfWork,
        lesson_repo: LessonRepository,
        calendar_queue: LessonCalendarQueue,
    ) -> None:
        self.uow = uow
        self.lesson_repo = lesson_repo
        self.calendar_queue = calendar_queue

    async def __call__(self, tutor_id: UserId, lesson_id: LessonId) -> None:
        lesson = await self.lesson_repo.get_by_id(lesson_id)
        if lesson is None or lesson.tutor_id != tutor_id:
            raise ResourceNotFoundError("Lesson", lesson_id)

        await self.lesson_repo.delete(lesson_id)
        await self.calendar_queue.enqueue(tutor_id, lesson_id)
        await self.uow.commit()


class GetLessonUseCase:
    def __init__(self, lesson_repo: LessonRepository) -> None:
        self.lesson_repo = lesson_repo

    async def __call__(self, tutor_id: UserId, lesson_id: LessonId) -> Lesson:
        lesson = await self.lesson_repo.get_by_id(lesson_id)
        if lesson is None or lesson.tutor_id != tutor_id:
            raise ResourceNotFoundError("Lesson", lesson_id)

        return lesson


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
