from pydantic import BaseModel, ConfigDict

from lumen.identity.application.dto.user import UserSummary
from lumen.shared.domain.value_objects import Money
from lumen.workspace.domain.entities import WorkspaceMembership
from lumen.workspace.domain.entities.workspace import WorkspaceName


class CreateWorkspaceCommand(BaseModel):
    model_config = ConfigDict(extra="forbid")

    name: WorkspaceName
    description: str | None = None
    lesson_price: Money | None = None


class UpdateWorkspaceCommand(BaseModel):
    model_config = ConfigDict(extra="forbid")

    name: WorkspaceName | None = None
    description: str | None = None
    lesson_price: Money | None = None


class WorkspaceMember(BaseModel):
    membership: WorkspaceMembership
    student: UserSummary
