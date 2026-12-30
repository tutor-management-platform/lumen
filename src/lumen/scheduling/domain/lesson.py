from datetime import datetime, timedelta
from enum import StrEnum

from pydantic import AwareDatetime, BaseModel, ConfigDict, Field, field_validator
from uuid6 import uuid7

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


class LessonDetails(BaseModel):
    model_config = ConfigDict(frozen=True, str_strip_whitespace=True)

    workspace_id: WorkspaceId | None = None
    title: str | None = Field(default=None, min_length=1, max_length=255)
    description: str | None = None
    meeting_url: str | None = None
    duration_minutes: int = Field(gt=0)
    price: Money | None = None

    @field_validator("meeting_url")
    @classmethod
    def _drop_a_blank_link(cls, meeting_url: str | None) -> str | None:
        return meeting_url or None


class Lesson(TimestampMixin):
    model_config = ConfigDict(validate_assignment=True)

    id: LessonId = Field(default_factory=lambda: LessonId(uuid7()))
    tutor_id: UserId
    series_id: LessonSeriesId | None = None
    is_series_exception: bool = False
    scheduled_start: AwareDatetime
    details: LessonDetails
    status: LessonStatus = LessonStatus.SCHEDULED
    chargeable: bool = False

    @property
    def scheduled_end(self) -> datetime:
        return self.scheduled_start + timedelta(minutes=self.details.duration_minutes)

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
        if status is LessonStatus.CANCELLED:
            self.mark_as_series_exception()
        self.updated_at = utcnow()

    def mark_as_series_exception(self) -> None:
        self.is_series_exception = self.series_id is not None

    def update(self, scheduled_start: datetime, details: LessonDetails) -> None:
        self.scheduled_start = scheduled_start
        self.details = details
        self.updated_at = utcnow()
