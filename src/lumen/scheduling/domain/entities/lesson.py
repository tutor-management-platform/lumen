from enum import StrEnum

from pydantic import AwareDatetime, ConfigDict, Field
from uuid6 import uuid7

from lumen.shared.domain.ids import LessonId, UserId, WorkspaceId
from lumen.shared.domain.mixins import TimestampMixin, utcnow
from lumen.shared.domain.value_objects import Money


class LessonStatus(StrEnum):
    SCHEDULED = "SCHEDULED"


class Lesson(TimestampMixin):
    model_config = ConfigDict(
        from_attributes=True, str_strip_whitespace=True, validate_assignment=True
    )

    id: LessonId = Field(default_factory=lambda: LessonId(uuid7()))
    tutor_id: UserId
    workspace_id: WorkspaceId | None = None
    title: str | None = Field(default=None, min_length=1, max_length=255)
    description: str | None = None
    meeting_url: str | None = None
    google_meet_space: str | None = Field(default=None, max_length=255)
    scheduled_start: AwareDatetime
    duration_minutes: int = Field(gt=0)
    status: LessonStatus = LessonStatus.SCHEDULED
    price: Money | None = None

    def update(
        self,
        workspace_id: WorkspaceId | None,
        title: str | None,
        description: str | None,
        meeting_url: str | None,
        scheduled_start: AwareDatetime,
        duration_minutes: int,
        price: Money | None,
        google_meet_space: str | None = None,
    ) -> None:
        self.workspace_id = workspace_id
        self.title = title
        self.description = description
        if meeting_url != self.meeting_url:
            self.google_meet_space = google_meet_space if meeting_url else None
        self.meeting_url = meeting_url
        self.scheduled_start = scheduled_start
        self.duration_minutes = duration_minutes
        self.price = price
        self.updated_at = utcnow()
