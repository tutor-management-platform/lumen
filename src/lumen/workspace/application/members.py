from dataclasses import dataclass
from datetime import datetime

from pydantic import BaseModel

from lumen.core.db.uow import UnitOfWork
from lumen.identity.application.users import UserSummary
from lumen.identity.domain.ports import UserRepository
from lumen.shared.domain.ids import TutorStudentId, UserId, WorkspaceId
from lumen.shared.errors import (
    InvalidInputError,
    InvalidStateError,
    ResourceAlreadyExistsError,
    ResourceNotFoundError,
)
from lumen.student.application.students import GetTutorStudentIdsByStudentUseCase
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


@dataclass(frozen=True, slots=True)
class AddStudentToWorkspaceUseCase:
    uow: UnitOfWork
    workspace_repo: WorkspaceRepository
    membership_repo: WorkspaceMembershipRepository
    tutor_student_repo: TutorStudentRepository
    user_repo: UserRepository

    async def __call__(
        self, tutor_id: UserId, workspace_id: WorkspaceId, tutor_student_id: TutorStudentId
    ) -> WorkspaceMember:
        await self.workspace_repo.get_for_tutor(tutor_id, workspace_id)
        entry = await self.tutor_student_repo.get_for_tutor(tutor_id, tutor_student_id)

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


@dataclass(frozen=True, slots=True)
class RemoveStudentFromWorkspaceUseCase:
    uow: UnitOfWork
    workspace_repo: WorkspaceRepository
    membership_repo: WorkspaceMembershipRepository
    submission_repo: HomeworkSubmissionRepository

    async def __call__(
        self, tutor_id: UserId, workspace_id: WorkspaceId, tutor_student_id: TutorStudentId
    ) -> None:
        await self.workspace_repo.get_for_tutor(tutor_id, workspace_id)
        if await self.submission_repo.has_work(workspace_id, tutor_student_id):
            raise InvalidStateError("The student has homework submissions in this workspace")

        membership = await self.membership_repo.get_active(workspace_id, tutor_student_id)
        if membership is None:
            raise ResourceNotFoundError("WorkspaceMembership", tutor_student_id)

        membership.remove()
        await self.membership_repo.update(membership)
        await self.uow.commit()


@dataclass(frozen=True, slots=True)
class GetWorkspaceMembersUseCase:
    workspace_repo: WorkspaceRepository
    membership_repo: WorkspaceMembershipRepository
    tutor_student_repo: TutorStudentRepository
    user_repo: UserRepository

    async def __call__(
        self, tutor_id: UserId, workspace_id: WorkspaceId, moment: datetime | None = None
    ) -> list[WorkspaceMember]:
        await self.workspace_repo.get_for_tutor(tutor_id, workspace_id)

        if moment is None:
            memberships = await self.membership_repo.list_active(workspace_id)
        else:
            history = await self.membership_repo.list_by_workspace(workspace_id)
            memberships = [membership for membership in history if membership.covers(moment)]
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


@dataclass(frozen=True, slots=True)
class GetMembershipHistoryUseCase:
    membership_repo: WorkspaceMembershipRepository

    async def __call__(self, tutor_id: UserId) -> list[WorkspaceMembership]:
        return await self.membership_repo.list_for_tutor(tutor_id)


@dataclass(frozen=True, slots=True)
class GetStudentMembershipHistoryUseCase:
    membership_repo: WorkspaceMembershipRepository
    get_tutor_student_ids: GetTutorStudentIdsByStudentUseCase

    async def __call__(self, student_id: UserId) -> list[WorkspaceMembership]:
        return await self.membership_repo.list_for_tutor_students(
            await self.get_tutor_student_ids(student_id)
        )
