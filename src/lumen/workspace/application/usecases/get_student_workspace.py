from lumen.core.errors import ResourceNotFoundError
from lumen.identity.domain.interfaces.repositories import UserRepository
from lumen.identity.domain.interfaces.security import AccessClaims
from lumen.shared.domain.ids import WorkspaceId
from lumen.student.domain.interfaces.repositories import TutorStudentRepository
from lumen.workspace.application.dto import StudentWorkspace, WorkspaceCoMember, WorkspaceTutor
from lumen.workspace.application.usecases.get_accessible_workspace import (
    GetAccessibleWorkspaceUseCase,
)
from lumen.workspace.domain.interfaces.repositories import WorkspaceMembershipRepository


class GetStudentWorkspaceUseCase:
    def __init__(
        self,
        get_accessible_workspace: GetAccessibleWorkspaceUseCase,
        membership_repo: WorkspaceMembershipRepository,
        tutor_student_repo: TutorStudentRepository,
        user_repo: UserRepository,
    ) -> None:
        self.get_accessible_workspace = get_accessible_workspace
        self.membership_repo = membership_repo
        self.tutor_student_repo = tutor_student_repo
        self.user_repo = user_repo

    async def __call__(self, claims: AccessClaims, workspace_id: WorkspaceId) -> StudentWorkspace:
        workspace = await self.get_accessible_workspace(claims, workspace_id)

        memberships = await self.membership_repo.list_active(workspace.id)
        entries = await self.tutor_student_repo.get_by_ids(
            [membership.tutor_student_id for membership in memberships]
        )
        student_id_by_entry = {entry.id: entry.student_id for entry in entries}

        users = await self.user_repo.get_by_ids([workspace.tutor_id, *student_id_by_entry.values()])
        user_by_id = {user.id: user for user in users}

        tutor = user_by_id.get(workspace.tutor_id)
        if tutor is None:
            raise ResourceNotFoundError("Workspace", workspace_id)

        member_users = [
            user_by_id[student_id]
            for membership in memberships
            if (student_id := student_id_by_entry.get(membership.tutor_student_id)) in user_by_id
        ]
        return StudentWorkspace(
            workspace=workspace,
            tutor=WorkspaceTutor(id=tutor.id, full_name=tutor.full_name),
            members=[
                WorkspaceCoMember(full_name=user.full_name, email=user.email)
                for user in member_users
            ],
        )
