from datetime import datetime, timedelta
from enum import StrEnum
from typing import Annotated

from pydantic import AfterValidator, AwareDatetime, ConfigDict, Field
from uuid6 import uuid7

from lumen.shared.domain.ids import LessonId, LessonSeriesId, UserId, WorkspaceId
from lumen.shared.domain.mixins import TimestampMixin, utcnow
from lumen.shared.domain.value_objects import Money

LessonMinutes = Annotated[int, Field(gt=0, le=23 * 60)]
MeetingUrl = Annotated[str | None, AfterValidator(lambda url: url or None)]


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
    meeting_url: MeetingUrl = None
    scheduled_start: AwareDatetime
    duration_minutes: LessonMinutes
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

    def change_status(self, status: LessonStatus, chargeable: bool = False) -> None:
        self.status = status
        self.chargeable = chargeable and status is LessonStatus.CANCELLED
        self.updated_at = utcnow()
        completed_ahead = status is LessonStatus.COMPLETED and not self.has_started(self.updated_at)
        if completed_ahead or status is LessonStatus.CANCELLED:
            self.mark_as_series_exception()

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
    ) -> None:
        self.workspace_id = workspace_id
        self.title = title
        self.description = description
        self.meeting_url = meeting_url
        self.scheduled_start = scheduled_start
        self.duration_minutes = duration_minutes
        self.price = price
        self.updated_at = utcnow()
