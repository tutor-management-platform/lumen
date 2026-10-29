from lumen.core.db.uow import UnitOfWork
from lumen.core.errors import InvalidStateError, ResourceNotFoundError
from lumen.shared.domain.ids import TutorStudentId, UserId, WorkspaceId
from lumen.workspace.domain.interfaces.repositories import (
    HomeworkSubmissionRepository,
    WorkspaceMembershipRepository,
    WorkspaceRepository,
)


class RemoveStudentFromWorkspaceUseCase:
    def __init__(
        self,
        uow: UnitOfWork,
        workspace_repo: WorkspaceRepository,
        membership_repo: WorkspaceMembershipRepository,
        submission_repo: HomeworkSubmissionRepository,
    ) -> None:
        self.uow = uow
        self.workspace_repo = workspace_repo
        self.membership_repo = membership_repo
        self.submission_repo = submission_repo

    async def __call__(
        self, tutor_id: UserId, workspace_id: WorkspaceId, tutor_student_id: TutorStudentId
    ) -> None:
        workspace = await self.workspace_repo.get_by_id(workspace_id)
        if workspace is None or workspace.tutor_id != tutor_id:
            raise ResourceNotFoundError("Workspace", workspace_id)
        if await self.submission_repo.has_work(workspace_id, tutor_student_id):
            raise InvalidStateError("The student has homework submissions in this workspace")

        await self.membership_repo.delete(workspace_id, tutor_student_id)
        await self.uow.commit()
