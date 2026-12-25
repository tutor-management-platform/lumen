from pydantic import BaseModel

from lumen.core.db.uow import UnitOfWork
from lumen.core.errors import (
    InvalidInputError,
    InvalidStateError,
    ResourceAlreadyExistsError,
    ResourceNotFoundError,
)
from lumen.identity.application.dto.user import UserSummary
from lumen.identity.domain.interfaces.repositories import UserRepository
from lumen.shared.domain.ids import TutorStudentId, UserId, WorkspaceId
from lumen.student.domain.ports import TutorStudentRepository
from lumen.workspace.domain.ports import (
    HomeworkSubmissionRepository,
    WorkspaceMembershipRepository,
    WorkspaceRepository,
)
from lumen.workspace.domain.workspace import WorkspaceMembership


class WorkspaceMember(BaseModel):
    membership: WorkspaceMembership
    student: UserSummary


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

        membership = await self.membership_repo.get_active(workspace_id, tutor_student_id)
        if membership is None:
            raise ResourceNotFoundError("WorkspaceMembership", tutor_student_id)

        membership.remove()
        await self.membership_repo.update(membership)
        await self.uow.commit()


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

        memberships = await self.membership_repo.list_active(workspace_id)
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


class GetMembershipHistoryUseCase:
    def __init__(self, membership_repo: WorkspaceMembershipRepository) -> None:
        self.membership_repo = membership_repo

    async def __call__(self, tutor_id: UserId) -> list[WorkspaceMembership]:
        return await self.membership_repo.list_by_tutor(tutor_id)
