from lumen.core.errors import AccessDeniedError, ResourceNotFoundError
from lumen.shared.domain.ids import TutorId, WorkspaceId
from lumen.workspace.domain.entities import Workspace
from lumen.workspace.domain.interfaces.repositories import WorkspaceRepository


async def load_owned_workspace(
    workspace_repo: WorkspaceRepository, tutor_id: TutorId, workspace_id: WorkspaceId
) -> Workspace:
    workspace = await workspace_repo.get_by_id(workspace_id)
    if workspace is None:
        raise ResourceNotFoundError("Workspace", workspace_id)
    if workspace.tutor_id != tutor_id:
        raise AccessDeniedError("Workspace does not belong to this tutor")
    return workspace
