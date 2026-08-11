from lumen.core.errors import ResourceNotFoundError
from lumen.identity.application.dto.user import UserSummary
from lumen.identity.domain.interfaces.repositories import UserRepository
from lumen.shared.domain.ids import UserId, WorkspaceId
from lumen.student.domain.interfaces.repositories import TutorStudentRepository
from lumen.workspace.application.dto.workspace import WorkspaceMember
from lumen.workspace.domain.interfaces.repositories import (
    WorkspaceMembershipRepository,
    WorkspaceRepository,
)


class GetWorkspaceMembersUseCase:
    def __init__(
        self,
        workspace_repo: WorkspaceRepository,
        membership_repo: WorkspaceMembershipRepository,
        tutor_student_repo: TutorStudentRepository,
        user_repo: UserRepository,
    ) -> None:
        self.workspace_repo = workspace_repo
        self.membership_repo = membership_repo
        self.tutor_student_repo = tutor_student_repo
        self.user_repo = user_repo

    async def __call__(self, tutor_id: UserId, workspace_id: WorkspaceId) -> list[WorkspaceMember]:
        workspace = await self.workspace_repo.get_by_id(workspace_id)
        if workspace is None or workspace.tutor_id != tutor_id:
            raise ResourceNotFoundError("Workspace", workspace_id)

        memberships = await self.membership_repo.list_by_workspace(workspace_id)
        if not memberships:
            return []

        entries = await self.tutor_student_repo.get_by_ids(
            [membership.tutor_student_id for membership in memberships]
        )
        student_id_by_entry = {entry.id: entry.student_id for entry in entries}

        students = await self.user_repo.get_by_ids(list(student_id_by_entry.values()))
        summary_by_id = {student.id: UserSummary.of(student) for student in students}

        return [
            WorkspaceMember(
                membership=membership,
                student=summary_by_id[student_id_by_entry[membership.tutor_student_id]],
            )
            for membership in memberships
            if student_id_by_entry.get(membership.tutor_student_id) in summary_by_id
        ]
