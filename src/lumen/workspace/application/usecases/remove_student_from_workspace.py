from lumen.core.db.uow import UnitOfWork
from lumen.core.errors import AccessDeniedError, ResourceNotFoundError
from lumen.core.usecase import UseCase
from lumen.shared.domain.ids import StudentId, TutorId, WorkspaceId
from lumen.workspace.domain.interfaces.repositories import (
    WorkspaceMembershipRepository,
    WorkspaceRepository,
)


class RemoveStudentFromWorkspaceUseCase(UseCase):
    def __init__(
        self,
        uow: UnitOfWork,
        workspace_repo: WorkspaceRepository,
        membership_repo: WorkspaceMembershipRepository,
    ) -> None:
        self.uow = uow
        self.workspace_repo = workspace_repo
        self.membership_repo = membership_repo

    async def execute(
        self, tutor_id: TutorId, workspace_id: WorkspaceId, student_id: StudentId
    ) -> None:
        workspace = await self.workspace_repo.get_by_id(workspace_id)
        if workspace is None:
            raise ResourceNotFoundError("Workspace", workspace_id)
        if workspace.tutor_id != tutor_id:
            raise AccessDeniedError("Workspace does not belong to this tutor")

        await self.membership_repo.delete(workspace_id, student_id)
        await self.uow.commit()
