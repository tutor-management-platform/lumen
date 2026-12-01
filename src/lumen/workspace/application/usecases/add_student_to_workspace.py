from lumen.core.db.uow import UnitOfWork
from lumen.core.errors import (
    InvalidInputError,
    ResourceAlreadyExistsError,
    ResourceNotFoundError,
)
from lumen.identity.application.dto.user import UserSummary
from lumen.identity.domain.interfaces.repositories import UserRepository
from lumen.shared.domain.ids import TutorStudentId, UserId, WorkspaceId
from lumen.student.domain.interfaces.repositories import TutorStudentRepository
from lumen.workspace.application.dto.workspace import WorkspaceMember
from lumen.workspace.domain.entities import WorkspaceMembership
from lumen.workspace.domain.interfaces.repositories import (
    WorkspaceMembershipRepository,
    WorkspaceRepository,
)


class AddStudentToWorkspaceUseCase:
    def __init__(
        self,
        uow: UnitOfWork,
        workspace_repo: WorkspaceRepository,
        membership_repo: WorkspaceMembershipRepository,
        tutor_student_repo: TutorStudentRepository,
        user_repo: UserRepository,
    ) -> None:
        self.uow = uow
        self.workspace_repo = workspace_repo
        self.membership_repo = membership_repo
        self.tutor_student_repo = tutor_student_repo
        self.user_repo = user_repo

    async def __call__(
        self, tutor_id: UserId, workspace_id: WorkspaceId, tutor_student_id: TutorStudentId
    ) -> WorkspaceMember:
        workspace = await self.workspace_repo.get_by_id(workspace_id)
        if workspace is None or workspace.tutor_id != tutor_id:
            raise ResourceNotFoundError("Workspace", workspace_id)

        entry = await self.tutor_student_repo.get_by_id(tutor_student_id)
        if entry is None or entry.tutor_id != tutor_id:
            raise ResourceNotFoundError("TutorStudent", tutor_student_id)

        if not entry.is_active:
            raise InvalidInputError("Student is archived")

        if await self.membership_repo.get_active(workspace_id, tutor_student_id) is not None:
            raise ResourceAlreadyExistsError("WorkspaceMembership", tutor_student_id)

        student = await self.user_repo.get_by_id(entry.student_id)
        if student is None:
            raise ResourceNotFoundError("User", entry.student_id)

        membership = WorkspaceMembership(
            workspace_id=workspace_id, tutor_student_id=tutor_student_id
        )
        await self.membership_repo.create(membership)

        await self.uow.commit()

        return WorkspaceMember(membership=membership, student=UserSummary.of(student))
