import re
from datetime import date, time
from decimal import Decimal
from enum import StrEnum
from typing import Annotated, Literal, Self
from zoneinfo import ZoneInfo

from pydantic import MISSING, AfterValidator, ConfigDict, Field, model_validator

from lumen.core.schemas.base import BaseSchema, RequestTimestamp, UtcTimestamp
from lumen.scheduling.application.attendance import LessonParticipant, SetLessonAttendanceCommand
from lumen.scheduling.application.lessons import (
    ChangeLessonStatusCommand,
    CreateLessonCommand,
    StudentLesson,
    UpdateLessonCommand,
)
from lumen.scheduling.application.series import (
    CreateLessonSeriesCommand,
    UpdateLessonSeriesCommand,
)
from lumen.scheduling.domain.absence import AttendanceStatus
from lumen.scheduling.domain.lesson import Lesson, LessonStatus, MeetingPlatform
from lumen.scheduling.domain.recurrence import Weekday
from lumen.scheduling.domain.series import MAX_LESSON_MINUTES, LessonSeriesSummary
from lumen.shared.domain.ids import (
    LessonId,
    LessonSeriesId,
    TutorStudentId,
    UserId,
    WorkspaceId,
)
from lumen.shared.domain.mixins import utcnow
from lumen.shared.domain.value_objects import CurrencyCode, Money, MoneyAmount


def _check_hours_and_minutes(value: time) -> time:
    if value.tzinfo is not None or value.second or value.microsecond:
        raise ValueError("start time must be hours and minutes without an offset")
    return value


RequestDate = Annotated[date, Field(ge=date(2000, 1, 1), le=date(2099, 12, 31))]
Weekdays = Annotated[list[Weekday], Field(min_length=1, max_length=7)]
IntervalWeeks = Annotated[int, Field(ge=1, le=4)]
StartTime = Annotated[time, AfterValidator(_check_hours_and_minutes)]


class LessonFieldsRequest(BaseSchema):
    model_config = ConfigDict(str_strip_whitespace=True)

    workspace_id: WorkspaceId | None = None
    title: str | None = Field(default=None, min_length=1, max_length=255)
    description: str | None = None
    meeting_url: str | None = None
    duration_minutes: int = Field(gt=0)
    price: MoneyAmount | None = None
    currency: CurrencyCode | None = None

    @model_validator(mode="after")
    def _check_price_is_complete(self) -> Self:
        if (self.price is None) != (self.currency is None):
            raise ValueError("price and currency must be given together")
        return self


class CreateLessonRequest(LessonFieldsRequest):
    meeting_platform: MeetingPlatform | None = None
    meeting_id: str | None = Field(default=None, max_length=255)
    scheduled_start: RequestTimestamp

    @model_validator(mode="after")
    def _check_meeting_is_complete(self) -> Self:
        _check_meeting(self.meeting_platform, self.meeting_id)
        return self

    def to_command(self) -> CreateLessonCommand:
        return CreateLessonCommand(
            workspace_id=self.workspace_id,
            title=self.title,
            description=self.description,
            meeting_url=self.meeting_url,
            meeting_platform=self.meeting_platform,
            meeting_id=self.meeting_id,
            scheduled_start=self.scheduled_start,
            duration_minutes=self.duration_minutes,
            price=Money.of(self.price, self.currency),
        )


class CreateLessonSeriesRequest(LessonFieldsRequest):
    duration_minutes: int = Field(gt=0, le=MAX_LESSON_MINUTES)
    weekdays: Weekdays
    interval_weeks: IntervalWeeks
    start_time: StartTime
    first_date: RequestDate
    end_date: RequestDate | None = None
    lesson_count: int | None = Field(default=None, ge=1, le=365)

    @model_validator(mode="after")
    def _check_one_end_is_given(self) -> Self:
        if (self.end_date is None) == (self.lesson_count is None):
            raise ValueError("exactly one of end date and lesson count must be given")
        return self

    def to_command(self) -> CreateLessonSeriesCommand:
        return CreateLessonSeriesCommand(
            workspace_id=self.workspace_id,
            title=self.title,
            description=self.description,
            meeting_url=self.meeting_url,
            duration_minutes=self.duration_minutes,
            price=Money.of(self.price, self.currency),
            weekdays=tuple(self.weekdays),
            interval_weeks=self.interval_weeks,
            start_time=self.start_time,
            first_date=self.first_date,
            end=self.end_date or self.lesson_count,
        )


class LessonScope(StrEnum):
    THIS = "this"
    FOLLOWING = "following"


class UpcomingLessonsAction(StrEnum):
    DELETE = "delete"
    KEEP = "keep"


class UpdateLessonFieldsRequest(BaseSchema):
    model_config = ConfigDict(str_strip_whitespace=True)

    workspace_id: WorkspaceId | MISSING | None = MISSING
    title: str | MISSING | None = Field(default=MISSING, min_length=1, max_length=255)
    description: str | MISSING | None = MISSING
    meeting_url: str | MISSING | None = MISSING
    duration_minutes: int | MISSING = Field(default=MISSING, gt=0)
    price: MoneyAmount | MISSING | None = MISSING
    currency: CurrencyCode | MISSING | None = MISSING

    @model_validator(mode="after")
    def _check_price_is_complete(self) -> Self:
        half_sent = (self.price is MISSING) != (self.currency is MISSING)
        if half_sent or (self.price is None) != (self.currency is None):
            raise ValueError("price and currency must be given together")
        return self

    @property
    def sent_price(self) -> Money | MISSING | None:
        if self.price is MISSING or self.currency is MISSING:
            return MISSING
        return Money.of(self.price, self.currency)


class UpdateLessonRequest(UpdateLessonFieldsRequest):
    meeting_platform: MeetingPlatform | None = None
    meeting_id: str | None = Field(default=None, max_length=255)
    scheduled_start: RequestTimestamp | MISSING = MISSING

    @model_validator(mode="after")
    def _check_meeting_is_complete(self) -> Self:
        _check_meeting(self.meeting_platform, self.meeting_id)
        return self

    def to_command(self) -> UpdateLessonCommand:
        return UpdateLessonCommand(
            workspace_id=self.workspace_id,
            title=self.title,
            description=self.description,
            meeting_url=self.meeting_url,
            meeting_platform=self.meeting_platform,
            meeting_id=self.meeting_id,
            scheduled_start=self.scheduled_start,
            duration_minutes=self.duration_minutes,
            price=self.sent_price,
        )


class UpdateLessonSeriesRequest(UpdateLessonFieldsRequest):
    duration_minutes: int | MISSING = Field(default=MISSING, gt=0, le=MAX_LESSON_MINUTES)
    weekdays: Weekdays | MISSING = MISSING
    interval_weeks: IntervalWeeks | MISSING = MISSING
    start_time: StartTime | MISSING = MISSING
    end_date: RequestDate | MISSING = MISSING

    def to_command(self) -> UpdateLessonSeriesCommand:
        return UpdateLessonSeriesCommand(
            workspace_id=self.workspace_id,
            title=self.title,
            description=self.description,
            meeting_url=self.meeting_url,
            duration_minutes=self.duration_minutes,
            price=self.sent_price,
            weekdays=MISSING if self.weekdays is MISSING else tuple(self.weekdays),
            interval_weeks=self.interval_weeks,
            start_time=self.start_time,
            end_date=self.end_date,
        )


def _check_meeting(platform: MeetingPlatform | None, meeting_id: str | None) -> None:
    if (platform is None) != (meeting_id is None):
        raise ValueError("meeting platform and meeting id must be given together")
    if platform is None or meeting_id is None:
        return

    pattern = {MeetingPlatform.GOOGLE_MEET: r"spaces/[\w-]+", MeetingPlatform.ZOOM: r"\d+"}
    if not re.fullmatch(pattern[platform], meeting_id):
        raise ValueError(f"{meeting_id} is not a {platform} meeting id")


class ChangeLessonStatusRequest(BaseSchema):
    status: LessonStatus
    chargeable: bool | None = None

    @model_validator(mode="after")
    def _check_cancellation_is_complete(self) -> Self:
        if self.status is LessonStatus.CANCELLED and self.chargeable is None:
            raise ValueError("chargeable is required to cancel a lesson")
        return self

    def to_command(self) -> ChangeLessonStatusCommand:
        return ChangeLessonStatusCommand(status=self.status, chargeable=bool(self.chargeable))


class SetLessonAttendanceRequest(BaseSchema):
    status: Literal[AttendanceStatus.ABSENT]
    chargeable: bool
    notified: bool

    def to_command(self) -> SetLessonAttendanceCommand:
        return SetLessonAttendanceCommand(chargeable=self.chargeable, notified=self.notified)


class LessonSummaryResponse(BaseSchema):
    id: LessonId
    workspace_id: WorkspaceId | None
    series_id: LessonSeriesId | None
    is_series_exception: bool
    title: str | None
    scheduled_start: UtcTimestamp
    duration_minutes: int
    status: LessonStatus
    chargeable: bool

    @classmethod
    def of(cls, lesson: Lesson) -> Self:
        now = utcnow()
        return cls(
            id=lesson.id,
            workspace_id=lesson.workspace_id,
            series_id=lesson.series_id,
            is_series_exception=lesson.is_series_exception,
            title=lesson.title,
            scheduled_start=lesson.scheduled_start,
            duration_minutes=lesson.duration_minutes,
            status=lesson.status_at(now),
            chargeable=lesson.is_chargeable_at(now),
        )


class LessonResponse(BaseSchema):
    id: LessonId
    tutor_id: UserId
    workspace_id: WorkspaceId | None
    series_id: LessonSeriesId | None
    is_series_exception: bool
    title: str | None
    description: str | None
    meeting_url: str | None
    scheduled_start: UtcTimestamp
    duration_minutes: int
    status: LessonStatus
    chargeable: bool
    price: Decimal | None
    currency: str | None
    created_at: UtcTimestamp
    updated_at: UtcTimestamp

    @classmethod
    def of(cls, lesson: Lesson) -> Self:
        price = lesson.price
        now = utcnow()
        return cls(
            id=lesson.id,
            tutor_id=lesson.tutor_id,
            workspace_id=lesson.workspace_id,
            series_id=lesson.series_id,
            is_series_exception=lesson.is_series_exception,
            title=lesson.title,
            description=lesson.description,
            meeting_url=lesson.meeting_url,
            scheduled_start=lesson.scheduled_start,
            duration_minutes=lesson.duration_minutes,
            status=lesson.status_at(now),
            chargeable=lesson.is_chargeable_at(now),
            price=price.amount if price else None,
            currency=price.currency if price else None,
            created_at=lesson.created_at,
            updated_at=lesson.updated_at,
        )


class LessonTutorResponse(BaseSchema):
    id: UserId
    full_name: str


class StudentLessonSummaryResponse(BaseSchema):
    id: LessonId
    workspace_id: WorkspaceId | None
    title: str | None
    scheduled_start: UtcTimestamp
    duration_minutes: int
    status: LessonStatus
    meeting_url: str | None
    tutor: LessonTutorResponse
    attendance: AttendanceStatus | None
    pays: bool | None

    @classmethod
    def of(cls, entry: StudentLesson) -> Self:
        lesson = entry.lesson
        return cls(
            id=lesson.id,
            workspace_id=lesson.workspace_id,
            title=lesson.title,
            scheduled_start=lesson.scheduled_start,
            duration_minutes=lesson.duration_minutes,
            status=entry.status,
            meeting_url=lesson.meeting_url,
            tutor=LessonTutorResponse(id=entry.tutor.id, full_name=entry.tutor.full_name),
            attendance=entry.attendance,
            pays=entry.pays,
        )


class StudentLessonResponse(StudentLessonSummaryResponse):
    tutor_id: UserId
    series_id: LessonSeriesId | None
    is_series_exception: bool
    description: str | None
    chargeable: bool
    created_at: UtcTimestamp
    updated_at: UtcTimestamp

    @classmethod
    def of(cls, entry: StudentLesson) -> Self:
        lesson = entry.lesson
        return cls(
            id=lesson.id,
            workspace_id=lesson.workspace_id,
            title=lesson.title,
            scheduled_start=lesson.scheduled_start,
            duration_minutes=lesson.duration_minutes,
            status=entry.status,
            meeting_url=lesson.meeting_url,
            tutor=LessonTutorResponse(id=entry.tutor.id, full_name=entry.tutor.full_name),
            attendance=entry.attendance,
            pays=entry.pays,
            tutor_id=lesson.tutor_id,
            series_id=lesson.series_id,
            is_series_exception=lesson.is_series_exception,
            description=lesson.description,
            chargeable=entry.chargeable,
            created_at=lesson.created_at,
            updated_at=lesson.updated_at,
        )


class LessonSeriesResponse(BaseSchema):
    id: LessonSeriesId
    workspace_id: WorkspaceId | None
    title: str | None
    description: str | None
    meeting_url: str | None
    duration_minutes: int
    price: Decimal | None
    currency: str | None
    weekdays: tuple[Weekday, ...]
    interval_weeks: int
    start_time: time
    timezone: ZoneInfo
    first_date: date
    end_date: date
    next_lesson_start: UtcTimestamp | None
    started_lessons: int
    remaining_lessons: int
    created_at: UtcTimestamp
    updated_at: UtcTimestamp

    @classmethod
    def of(cls, summary: LessonSeriesSummary) -> Self:
        series = summary.series
        rule = series.rule
        details = series.details
        price = details.price
        return cls(
            id=series.id,
            workspace_id=details.workspace_id,
            title=details.title,
            description=details.description,
            meeting_url=details.meeting_url,
            duration_minutes=details.duration_minutes,
            price=price.amount if price else None,
            currency=price.currency if price else None,
            weekdays=rule.weekdays,
            interval_weeks=rule.interval_weeks,
            start_time=rule.start_time,
            timezone=rule.timezone,
            first_date=rule.first_date,
            end_date=rule.last_date,
            next_lesson_start=summary.next_lesson_start,
            started_lessons=summary.started_lessons,
            remaining_lessons=summary.remaining_lessons,
            created_at=series.created_at,
            updated_at=series.updated_at,
        )


class LessonParticipantResponse(BaseSchema):
    tutor_student_id: TutorStudentId
    student_id: UserId
    full_name: str
    photo_url: str | None
    status: AttendanceStatus
    chargeable: bool
    notified: bool

    @classmethod
    def of(cls, participant: LessonParticipant) -> Self:
        absence = participant.absence
        student = participant.member.student
        return cls(
            tutor_student_id=participant.member.membership.tutor_student_id,
            student_id=student.id,
            full_name=student.full_name,
            photo_url=student.photo_url,
            status=AttendanceStatus.ABSENT if absence else AttendanceStatus.ATTENDED,
            chargeable=absence.chargeable if absence else True,
            notified=absence.notified if absence else False,
        )


class CreateMeetingRequest(BaseSchema):
    platform: MeetingPlatform


class MeetingResponse(BaseSchema):
    meeting_url: str
    meeting_platform: MeetingPlatform
    meeting_id: str
