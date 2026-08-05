from lumen.core.errors import InvalidInputError, ResourceAlreadyExistsError, ResourceNotFoundError
from lumen.core.usecase import UseCase
from lumen.identity.application.services import IdentityQueryService
from lumen.shared.domain.ids import StudentId, TutorId, WorkspaceId
from lumen.student.application.services import StudentRosterQueryService
from lumen.workspace.application.dto.workspace import WorkspaceMember
from lumen.workspace.application.usecases.ownership import load_owned_workspace
from lumen.workspace.domain.entities import WorkspaceMembership
from lumen.workspace.domain.interfaces.repositories import (
    WorkspaceMembershipRepository,
    WorkspaceRepository,
)


class AddStudentToWorkspaceUseCase(UseCase):
    def __init__(
        self,
        workspace_repo: WorkspaceRepository,
        membership_repo: WorkspaceMembershipRepository,
        roster_query_service: StudentRosterQueryService,
        identity_query_service: IdentityQueryService,
    ) -> None:
        self.workspace_repo = workspace_repo
        self.membership_repo = membership_repo
        self.roster_query_service = roster_query_service
        self.identity_query_service = identity_query_service

    async def execute(
        self, tutor_id: TutorId, workspace_id: WorkspaceId, student_id: StudentId
    ) -> WorkspaceMember:
        await load_owned_workspace(self.workspace_repo, tutor_id, workspace_id)

        if not await self.roster_query_service.exists_in_roster(tutor_id, student_id):
            raise InvalidInputError("Student is not in tutor's roster")

        if await self.membership_repo.exists(workspace_id, student_id):
            raise ResourceAlreadyExistsError("WorkspaceMembership", student_id)

        membership = WorkspaceMembership(workspace_id=workspace_id, student_id=student_id)
        await self.membership_repo.save(membership)

        student = await self.identity_query_service.get_by_id(student_id)
        if student is None:
            raise ResourceNotFoundError("User", student_id)

        return WorkspaceMember(membership=membership, student=student)
