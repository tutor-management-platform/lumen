import re
from decimal import Decimal
from typing import Literal, Self

from pydantic import MISSING, ConfigDict, Field, model_validator

from lumen.core.schemas.base import BaseSchema, RequestTimestamp, UtcTimestamp
from lumen.scheduling.application.attendance import LessonParticipant, SetLessonAttendanceCommand
from lumen.scheduling.application.lessons import (
    ChangeLessonStatusCommand,
    CreateLessonCommand,
    UpdateLessonCommand,
)
from lumen.scheduling.domain.attendance import AttendanceStatus
from lumen.scheduling.domain.lesson import Lesson, LessonStatus, MeetingPlatform
from lumen.shared.domain.ids import LessonId, TutorStudentId, UserId, WorkspaceId
from lumen.shared.domain.mixins import utcnow
from lumen.shared.domain.value_objects import CurrencyCode, Money, MoneyAmount


class CreateLessonRequest(BaseSchema):
    model_config = ConfigDict(str_strip_whitespace=True)

    workspace_id: WorkspaceId | None = None
    title: str | None = Field(default=None, min_length=1, max_length=255)
    description: str | None = None
    meeting_url: str | None = None
    meeting_platform: MeetingPlatform | None = None
    meeting_id: str | None = Field(default=None, max_length=255)
    scheduled_start: RequestTimestamp
    duration_minutes: int = Field(gt=0)
    price: MoneyAmount | None = None
    currency: CurrencyCode | None = None

    @model_validator(mode="after")
    def _check_price_is_complete(self) -> Self:
        if (self.price is None) != (self.currency is None):
            raise ValueError("price and currency must be given together")
        return self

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


class UpdateLessonRequest(BaseSchema):
    model_config = ConfigDict(str_strip_whitespace=True)

    workspace_id: WorkspaceId | MISSING | None = MISSING
    title: str | MISSING | None = Field(default=MISSING, min_length=1, max_length=255)
    description: str | MISSING | None = MISSING
    meeting_url: str | MISSING | None = MISSING
    meeting_platform: MeetingPlatform | None = None
    meeting_id: str | None = Field(default=None, max_length=255)
    scheduled_start: RequestTimestamp | MISSING = MISSING
    duration_minutes: int | MISSING = Field(default=MISSING, gt=0)
    price: MoneyAmount | MISSING | None = MISSING
    currency: CurrencyCode | MISSING | None = MISSING

    @model_validator(mode="after")
    def _check_price_is_complete(self) -> Self:
        half_sent = (self.price is MISSING) != (self.currency is MISSING)
        if half_sent or (self.price is None) != (self.currency is None):
            raise ValueError("price and currency must be given together")
        return self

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
            price=MISSING
            if self.price is MISSING or self.currency is MISSING
            else Money.of(self.price, self.currency),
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
        return SetLessonAttendanceCommand(
            status=self.status, chargeable=self.chargeable, notified=self.notified
        )


class LessonSummaryResponse(BaseSchema):
    id: LessonId
    workspace_id: WorkspaceId | None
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
        attendance = participant.attendance
        student = participant.member.student
        return cls(
            tutor_student_id=participant.member.membership.tutor_student_id,
            student_id=student.id,
            full_name=student.full_name,
            photo_url=student.photo_url,
            status=attendance.status if attendance else AttendanceStatus.ATTENDED,
            chargeable=attendance.chargeable if attendance else True,
            notified=attendance.notified if attendance else False,
        )


class CreateMeetingRequest(BaseSchema):
    platform: MeetingPlatform


class MeetingResponse(BaseSchema):
    meeting_url: str
    meeting_platform: MeetingPlatform
    meeting_id: str
