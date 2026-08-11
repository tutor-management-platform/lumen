from uuid import uuid4

from pydantic import AwareDatetime, BaseModel, ConfigDict, Field

from lumen.shared.domain.ids import TutorStudentId, WorkspaceId, WorkspaceMembershipId
from lumen.shared.domain.mixins import utcnow


class WorkspaceMembership(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: WorkspaceMembershipId = Field(default_factory=lambda: WorkspaceMembershipId(uuid4()))
    workspace_id: WorkspaceId
    tutor_student_id: TutorStudentId
    added_at: AwareDatetime = Field(default_factory=utcnow)

    def __eq__(self, other: object) -> bool:
        if not isinstance(other, WorkspaceMembership):
            return NotImplemented
        return self.id == other.id

    def __hash__(self) -> int:
        return hash(self.id)
