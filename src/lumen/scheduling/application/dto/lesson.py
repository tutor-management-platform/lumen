from pydantic import AwareDatetime, BaseModel, ConfigDict, Field

from lumen.scheduling.domain.entities import (
    AttendanceStatus,
    LessonAttendance,
    LessonStatus,
    MeetingPlatform,
)
from lumen.shared.domain.ids import WorkspaceId
from lumen.shared.domain.value_objects import Money
from lumen.workspace.application.dto import WorkspaceMember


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


class SetLessonAttendanceCommand(BaseModel):
    model_config = ConfigDict(extra="forbid")

    status: AttendanceStatus
    chargeable: bool
    notified: bool


class LessonParticipant(BaseModel):
    member: WorkspaceMember
    attendance: LessonAttendance | None
