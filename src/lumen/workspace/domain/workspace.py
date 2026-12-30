from datetime import datetime
from typing import Annotated

from pydantic import AwareDatetime, BaseModel, ConfigDict, Field, StringConstraints
from uuid6 import uuid7

from lumen.shared.domain.enums import CaseInsensitiveStrEnum
from lumen.shared.domain.ids import (
    MaterialId,
    TutorStudentId,
    UserId,
    WorkspaceId,
    WorkspaceMembershipId,
)
from lumen.shared.domain.mixins import TimestampMixin, utcnow
from lumen.shared.domain.value_objects import Money
from lumen.shared.errors import InvalidStateError

MAX_NAME_LENGTH = 255

WorkspaceName = Annotated[
    str, StringConstraints(strip_whitespace=True, min_length=1, max_length=MAX_NAME_LENGTH)
]


class WorkspaceStatus(CaseInsensitiveStrEnum):
    ACTIVE = "ACTIVE"
    ARCHIVED = "ARCHIVED"


class Workspace(TimestampMixin):
    model_config = ConfigDict(from_attributes=True, validate_assignment=True)

    id: WorkspaceId = Field(default_factory=lambda: WorkspaceId(uuid7()))
    tutor_id: UserId
    name: WorkspaceName
    description: str | None = None
    lesson_price: Money | None = None
    status: WorkspaceStatus = WorkspaceStatus.ACTIVE

    @property
    def is_active(self) -> bool:
        return self.status is WorkspaceStatus.ACTIVE

    def ensure_active(self) -> None:
        if not self.is_active:
            raise InvalidStateError("Workspace is archived")

    def update(self, name: str, description: str | None, lesson_price: Money | None) -> None:
        self.name = name
        self.description = description
        self.lesson_price = lesson_price
        self.updated_at = utcnow()

    def archive(self) -> None:
        if self.status is WorkspaceStatus.ARCHIVED:
            raise InvalidStateError("Workspace is already archived")
        self.status = WorkspaceStatus.ARCHIVED
        self.updated_at = utcnow()

    def activate(self) -> None:
        if self.status is WorkspaceStatus.ACTIVE:
            raise InvalidStateError("Workspace is already active")
        self.status = WorkspaceStatus.ACTIVE
        self.updated_at = utcnow()

    def __eq__(self, other: object) -> bool:
        if not isinstance(other, Workspace):
            return NotImplemented
        return self.id == other.id

    def __hash__(self) -> int:
        return hash(self.id)


class WorkspaceMembership(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: WorkspaceMembershipId = Field(default_factory=lambda: WorkspaceMembershipId(uuid7()))
    workspace_id: WorkspaceId
    tutor_student_id: TutorStudentId
    added_at: AwareDatetime = Field(default_factory=utcnow)
    removed_at: AwareDatetime | None = None

    def covers(self, moment: datetime) -> bool:
        return self.added_at <= moment and (self.removed_at is None or self.removed_at > moment)

    def remove(self) -> None:
        self.removed_at = utcnow()

    def __eq__(self, other: object) -> bool:
        if not isinstance(other, WorkspaceMembership):
            return NotImplemented
        return self.id == other.id

    def __hash__(self) -> int:
        return hash(self.id)


class WorkspaceMaterial(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    workspace_id: WorkspaceId
    material_id: MaterialId
    attached_at: AwareDatetime = Field(default_factory=utcnow)
