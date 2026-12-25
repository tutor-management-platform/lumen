from pydantic import BaseModel, ConfigDict

from lumen.identity.application.dto.user import UserSummary
from lumen.shared.domain.ids import UserId
from lumen.shared.domain.value_objects import Email, Money
from lumen.workspace.domain.entities import Workspace, WorkspaceMembership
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


class WorkspaceTutor(BaseModel):
    id: UserId
    full_name: str


class WorkspaceCoMember(BaseModel):
    full_name: str
    email: Email


class StudentWorkspace(BaseModel):
    workspace: Workspace
    tutor: WorkspaceTutor
    members: list[WorkspaceCoMember]
