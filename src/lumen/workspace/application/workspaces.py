from dataclasses import dataclass
from typing import assert_never

from pydantic import MISSING, BaseModel, ConfigDict
from uuid6 import uuid7

from lumen.core.db.uow import UnitOfWork
from lumen.core.outbox import Outbox
from lumen.core.storage.outbox import DeleteStoredFolder
from lumen.identity.application.ports import AccessClaims
from lumen.identity.domain.ports import UserRepository
from lumen.identity.domain.user import Role
from lumen.shared.domain.ids import UserId, WorkspaceId
from lumen.shared.domain.value_objects import Email, Money
from lumen.shared.errors import ResourceNotFoundError
from lumen.shared.pagination import Page, PageRequest
from lumen.student.application.students import GetTutorStudentIdsByStudentUseCase
from lumen.student.domain.ports import TutorStudentRepository
from lumen.workspace.domain.ports import (
    HomeworkRepository,
    HomeworkSubmissionRepository,
    WorkspaceMembershipRepository,
    WorkspaceRepository,
)
from lumen.workspace.domain.workspace import Workspace, WorkspaceName, WorkspaceStatus


class CreateWorkspaceCommand(BaseModel):
    model_config = ConfigDict(extra="forbid")

    name: WorkspaceName
    description: str | None = None
    lesson_price: Money | None = None


class UpdateWorkspaceCommand(BaseModel):
    model_config = ConfigDict(extra="forbid")

    name: WorkspaceName | MISSING = MISSING
    description: str | MISSING | None = MISSING
    lesson_price: Money | MISSING | None = MISSING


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


class HomeworkCount(BaseModel):
    homeworks: int
    submissions: int


@dataclass(frozen=True, slots=True)
class WorkspaceService:
    workspace_repo: WorkspaceRepository
    homework_repo: HomeworkRepository
    submission_repo: HomeworkSubmissionRepository
    outbox: Outbox

    async def count_homework(self, tutor_id: UserId, workspace_id: WorkspaceId) -> HomeworkCount:
        workspace = await self.workspace_repo.get_for_tutor(tutor_id, workspace_id)
        return HomeworkCount(
            homeworks=await self.homework_repo.count(workspace.id),
            submissions=await self.submission_repo.count_submitted(workspace.id),
        )

    async def delete(self, tutor_id: UserId, workspace_id: WorkspaceId) -> None:
        workspace = await self.workspace_repo.get_for_tutor(tutor_id, workspace_id)
        for homework_id in await self.homework_repo.delete_all(workspace.id):
            await self.outbox.enqueue(
                uuid7(), DeleteStoredFolder(prefix=f"homeworks/{homework_id}")
            )
        await self.workspace_repo.delete(workspace.id)


@dataclass(frozen=True, slots=True)
class CreateWorkspaceUseCase:
    uow: UnitOfWork
    workspace_repo: WorkspaceRepository

    async def __call__(self, tutor_id: UserId, command: CreateWorkspaceCommand) -> Workspace:
        workspace = Workspace(
            tutor_id=tutor_id,
            name=command.name,
            description=command.description,
            lesson_price=command.lesson_price,
        )
        await self.workspace_repo.create(workspace)
        await self.uow.commit()

        return workspace


@dataclass(frozen=True, slots=True)
class UpdateWorkspaceUseCase:
    uow: UnitOfWork
    workspace_repo: WorkspaceRepository

    async def __call__(
        self, tutor_id: UserId, workspace_id: WorkspaceId, command: UpdateWorkspaceCommand
    ) -> Workspace:
        workspace = await self.workspace_repo.get_for_tutor(tutor_id, workspace_id)

        workspace.update(
            name=command.name if command.name is not MISSING else workspace.name,
            description=command.description
            if command.description is not MISSING
            else workspace.description,
            lesson_price=command.lesson_price
            if command.lesson_price is not MISSING
            else workspace.lesson_price,
        )
        await self.workspace_repo.update(workspace)
        await self.uow.commit()

        return workspace


@dataclass(frozen=True, slots=True)
class GetWorkspaceUseCase:
    workspace_repo: WorkspaceRepository

    async def __call__(self, tutor_id: UserId, workspace_id: WorkspaceId) -> Workspace:
        return await self.workspace_repo.get_for_tutor(tutor_id, workspace_id)


@dataclass(frozen=True, slots=True)
class GetAccessibleWorkspaceUseCase:
    workspace_repo: WorkspaceRepository
    get_tutor_student_ids: GetTutorStudentIdsByStudentUseCase

    async def __call__(self, claims: AccessClaims, workspace_id: WorkspaceId) -> Workspace:
        match claims.role:
            case Role.TUTOR:
                return await self.workspace_repo.get_for_tutor(claims.user_id, workspace_id)
            case Role.STUDENT:
                return await self.workspace_repo.get_for_student(
                    await self.get_tutor_student_ids(claims.user_id), workspace_id
                )
            case _:
                assert_never(claims.role)


@dataclass(frozen=True, slots=True)
class GetStudentWorkspaceUseCase:
    workspace_repo: WorkspaceRepository
    membership_repo: WorkspaceMembershipRepository
    tutor_student_repo: TutorStudentRepository
    user_repo: UserRepository
    get_tutor_student_ids: GetTutorStudentIdsByStudentUseCase

    async def __call__(self, student_id: UserId, workspace_id: WorkspaceId) -> StudentWorkspace:
        workspace = await self.workspace_repo.get_for_student(
            await self.get_tutor_student_ids(student_id), workspace_id
        )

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
            user_by_id[member_id]
            for membership in memberships
            if (member_id := student_id_by_entry.get(membership.tutor_student_id)) in user_by_id
        ]
        return StudentWorkspace(
            workspace=workspace,
            tutor=WorkspaceTutor(id=tutor.id, full_name=tutor.full_name),
            members=[
                WorkspaceCoMember(full_name=user.full_name, email=user.email)
                for user in member_users
            ],
        )


@dataclass(frozen=True, slots=True)
class GetWorkspacesUseCase:
    workspace_repo: WorkspaceRepository
    get_tutor_student_ids: GetTutorStudentIdsByStudentUseCase

    async def __call__(
        self, claims: AccessClaims, status: WorkspaceStatus | None, page: PageRequest
    ) -> Page[Workspace]:
        match claims.role:
            case Role.TUTOR:
                return await self.workspace_repo.list_for_tutor(claims.user_id, status, page)
            case Role.STUDENT:
                ids = await self.get_tutor_student_ids(claims.user_id)
                return await self.workspace_repo.list_for_student(ids, status, page)
            case _:
                assert_never(claims.role)


@dataclass(frozen=True, slots=True)
class ArchiveWorkspaceUseCase:
    uow: UnitOfWork
    workspace_repo: WorkspaceRepository

    async def __call__(self, tutor_id: UserId, workspace_id: WorkspaceId) -> None:
        workspace = await self.workspace_repo.get_for_tutor(tutor_id, workspace_id)

        workspace.archive()
        await self.workspace_repo.update(workspace)
        await self.uow.commit()


@dataclass(frozen=True, slots=True)
class ActivateWorkspaceUseCase:
    uow: UnitOfWork
    workspace_repo: WorkspaceRepository

    async def __call__(self, tutor_id: UserId, workspace_id: WorkspaceId) -> None:
        workspace = await self.workspace_repo.get_for_tutor(tutor_id, workspace_id)

        workspace.activate()
        await self.workspace_repo.update(workspace)
        await self.uow.commit()
