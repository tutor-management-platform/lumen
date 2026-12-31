from datetime import datetime, timedelta
from enum import StrEnum

from pydantic import AwareDatetime, ConfigDict, Field
from uuid6 import uuid7

from lumen.scheduling.domain.absence import AttendanceStatus, LessonAbsence
from lumen.shared.domain.ids import LessonId, LessonSeriesId, UserId, WorkspaceId
from lumen.shared.domain.mixins import TimestampMixin, utcnow
from lumen.shared.domain.value_objects import Money


class LessonStatus(StrEnum):
    SCHEDULED = "SCHEDULED"
    COMPLETED = "COMPLETED"
    CANCELLED = "CANCELLED"


class MeetingPlatform(StrEnum):
    GOOGLE_MEET = "GOOGLE_MEET"
    ZOOM = "ZOOM"


class Lesson(TimestampMixin):
    model_config = ConfigDict(
        from_attributes=True, str_strip_whitespace=True, validate_assignment=True
    )

    id: LessonId = Field(default_factory=lambda: LessonId(uuid7()))
    tutor_id: UserId
    workspace_id: WorkspaceId | None = None
    series_id: LessonSeriesId | None = None
    is_series_exception: bool = False
    title: str | None = Field(default=None, min_length=1, max_length=255)
    description: str | None = None
    meeting_url: str | None = None
    meeting_platform: MeetingPlatform | None = None
    meeting_id: str | None = Field(default=None, max_length=255)
    scheduled_start: AwareDatetime
    duration_minutes: int = Field(gt=0)
    status: LessonStatus = LessonStatus.SCHEDULED
    chargeable: bool = False
    price: Money | None = None

    @property
    def scheduled_end(self) -> datetime:
        return self.scheduled_start + timedelta(minutes=self.duration_minutes)

    @property
    def follows_series(self) -> bool:
        return self.series_id is not None and not self.is_series_exception

    def has_started(self, now: datetime) -> bool:
        return self.scheduled_start <= now

    def status_at(self, now: datetime) -> LessonStatus:
        if self.status is LessonStatus.SCHEDULED and now >= self.scheduled_end:
            return LessonStatus.COMPLETED
        return self.status

    def is_chargeable_at(self, now: datetime) -> bool:
        status = self.status_at(now)
        return status is LessonStatus.COMPLETED or (
            status is LessonStatus.CANCELLED and self.chargeable
        )

    def attendance_of_member(
        self, now: datetime, joined: bool, absence: LessonAbsence | None
    ) -> AttendanceStatus | None:
        if absence is not None:
            return AttendanceStatus.ABSENT
        if joined and self.status_at(now) is LessonStatus.COMPLETED:
            return AttendanceStatus.ATTENDED
        return None

    def is_charged_to_member(
        self, now: datetime, joined: bool, absence: LessonAbsence | None
    ) -> bool | None:
        status = self.status_at(now)
        if status is LessonStatus.SCHEDULED:
            return None
        excused = absence is not None and not absence.chargeable
        return (
            joined
            and self.workspace_id is not None
            and self.price is not None
            and self.is_chargeable_at(now)
            and not (excused and status is LessonStatus.COMPLETED)
        )

    def change_status(self, status: LessonStatus, chargeable: bool = False) -> None:
        self.status = status
        self.chargeable = chargeable and status is LessonStatus.CANCELLED
        if status is LessonStatus.CANCELLED:
            self.mark_as_series_exception()
        self.updated_at = utcnow()

    def mark_as_series_exception(self) -> None:
        self.is_series_exception = self.series_id is not None

    def update(
        self,
        workspace_id: WorkspaceId | None,
        title: str | None,
        description: str | None,
        meeting_url: str | None,
        scheduled_start: AwareDatetime,
        duration_minutes: int,
        price: Money | None,
        meeting_platform: MeetingPlatform | None = None,
        meeting_id: str | None = None,
    ) -> None:
        self.workspace_id = workspace_id
        self.title = title
        self.description = description
        if meeting_url != self.meeting_url:
            self.meeting_platform = meeting_platform if meeting_url else None
            self.meeting_id = meeting_id if meeting_url else None
        self.meeting_url = meeting_url
        self.scheduled_start = scheduled_start
        self.duration_minutes = duration_minutes
        self.price = price
        self.updated_at = utcnow()
