from pydantic import AwareDatetime, BaseModel, ConfigDict, Field
from uuid6 import uuid7

from lumen.shared.domain.ids import TutorStudentId, WorkspaceId, WorkspaceMembershipId
from lumen.shared.domain.mixins import utcnow


class WorkspaceMembership(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: WorkspaceMembershipId = Field(default_factory=lambda: WorkspaceMembershipId(uuid7()))
    workspace_id: WorkspaceId
    tutor_student_id: TutorStudentId
    added_at: AwareDatetime = Field(default_factory=utcnow)
    removed_at: AwareDatetime | None = None

    def remove(self) -> None:
        self.removed_at = utcnow()

    def __eq__(self, other: object) -> bool:
        if not isinstance(other, WorkspaceMembership):
            return NotImplemented
        return self.id == other.id

    def __hash__(self) -> int:
        return hash(self.id)
