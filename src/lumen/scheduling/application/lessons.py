from collections.abc import Sequence
from dataclasses import dataclass
from datetime import datetime, timedelta

from pydantic import MISSING, AwareDatetime, BaseModel, ConfigDict, Field

from lumen.core.db.uow import UnitOfWork
from lumen.identity.application.users import (
    GetTutorProfileUseCase,
    GetUserSummariesUseCase,
    UserSummary,
)
from lumen.scheduling.application.calendar import LessonCalendarQueue
from lumen.scheduling.domain.absence import Attendance, LessonAbsence
from lumen.scheduling.domain.lesson import Lesson, LessonStatus, MeetingPlatform
from lumen.scheduling.domain.ports import (
    LessonAbsenceRepository,
    LessonRepository,
    LessonSeriesRepository,
)
from lumen.shared.domain.ids import LessonId, UserId, WorkspaceId
from lumen.shared.domain.mixins import utcnow
from lumen.shared.domain.value_objects import Money
from lumen.shared.errors import InvalidInputError
from lumen.workspace.application.members import GetStudentMembershipHistoryUseCase
from lumen.workspace.application.workspaces import (
    GetAccessibleWorkspaceIdsUseCase,
    GetWorkspaceUseCase,
)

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
    meeting_platform: MeetingPlatform | None = None
    meeting_id: str | None = Field(default=None, max_length=255)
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
    meeting_platform: MeetingPlatform | None = None
    meeting_id: str | None = Field(default=None, max_length=255)
    scheduled_start: AwareDatetime | MISSING = MISSING


class StudentLesson(BaseModel):
    lesson: Lesson
    tutor: UserSummary
    attendance: Attendance | None
    pays: bool | None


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
        price = price or workspace.lesson_price
    if price is None:
        profile = await get_profile(tutor_id)
        price = profile.default_lesson_price if profile else None
    return price


def check_range(start: datetime, end: datetime) -> None:
    if start >= end:
        raise InvalidInputError("Range start must be before its end")
    if end - start > MAX_RANGE:
        raise InvalidInputError(f"Range must not exceed {MAX_RANGE.days} days")


def attendance_of(
    lesson: Lesson, now: datetime, joined: bool, absence: LessonAbsence | None
) -> Attendance | None:
    if absence is not None:
        return Attendance.ABSENT
    if joined and lesson.status_at(now) is LessonStatus.COMPLETED:
        return Attendance.ATTENDED
    return None


def sent_or[T](sent: T | MISSING, current: T) -> T:
    return current if sent is MISSING else sent


def apply_changes(lesson: Lesson, command: UpdateLessonCommand) -> None:
    lesson.update(
        workspace_id=sent_or(command.workspace_id, lesson.workspace_id),
        title=sent_or(command.title, lesson.title),
        description=sent_or(command.description, lesson.description),
        meeting_url=sent_or(command.meeting_url, lesson.meeting_url),
        scheduled_start=sent_or(command.scheduled_start, lesson.scheduled_start),
        duration_minutes=sent_or(command.duration_minutes, lesson.duration_minutes),
        price=sent_or(command.price, lesson.price),
        meeting_platform=command.meeting_platform,
        meeting_id=command.meeting_id,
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

        apply_changes(lesson, command)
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
        check_range(start, end)

        return await self.lesson_repo.list_in_range(tutor_id, start, end, status, workspace_id)


@dataclass(frozen=True, slots=True)
class DescribeStudentLessonsUseCase:
    absence_repo: LessonAbsenceRepository
    get_membership_history: GetStudentMembershipHistoryUseCase
    get_users: GetUserSummariesUseCase

    async def __call__(self, student_id: UserId, lessons: Sequence[Lesson]) -> list[StudentLesson]:
        if not lessons:
            return []
        now = utcnow()
        workspace_ids = {lesson.workspace_id for lesson in lessons}
        periods = [
            period
            for period in await self.get_membership_history(student_id)
            if period.workspace_id in workspace_ids
        ]
        absences = {
            absence.lesson_id: absence
            for absence in await self.absence_repo.list_for_students(
                [lesson.id for lesson in lessons],
                list({period.tutor_student_id for period in periods}),
            )
        }
        tutors = {
            tutor.id: tutor
            for tutor in await self.get_users(list({lesson.tutor_id for lesson in lessons}))
        }

        described = []
        for lesson in lessons:
            joined = any(
                period.workspace_id == lesson.workspace_id and period.covers(lesson.scheduled_start)
                for period in periods
            )
            absence = absences.get(lesson.id)
            described.append(
                StudentLesson(
                    lesson=lesson,
                    tutor=tutors[lesson.tutor_id],
                    attendance=attendance_of(lesson, now, joined, absence),
                    pays=lesson.is_charged_to_member(
                        now, joined, absence is not None and not absence.chargeable
                    ),
                )
            )
        return described


@dataclass(frozen=True, slots=True)
class GetStudentLessonsUseCase:
    lesson_repo: LessonRepository
    get_accessible_workspace_ids: GetAccessibleWorkspaceIdsUseCase
    describe: DescribeStudentLessonsUseCase

    async def __call__(
        self,
        student_id: UserId,
        start: datetime,
        end: datetime,
        status: LessonStatus | None = None,
        workspace_id: WorkspaceId | None = None,
    ) -> list[StudentLesson]:
        check_range(start, end)

        workspace_ids = await self.get_accessible_workspace_ids(student_id)
        if workspace_id is not None:
            workspace_ids = [workspace_id] if workspace_id in workspace_ids else []
        if not workspace_ids:
            return []

        lessons = await self.lesson_repo.list_in_workspaces(workspace_ids, start, end, status)
        return await self.describe(student_id, lessons)


@dataclass(frozen=True, slots=True)
class GetStudentLessonUseCase:
    lesson_repo: LessonRepository
    get_accessible_workspace_ids: GetAccessibleWorkspaceIdsUseCase
    describe: DescribeStudentLessonsUseCase

    async def __call__(self, student_id: UserId, lesson_id: LessonId) -> StudentLesson:
        lesson = await self.lesson_repo.get_in_workspaces(
            await self.get_accessible_workspace_ids(student_id), lesson_id
        )
        [described] = await self.describe(student_id, [lesson])
        return described
