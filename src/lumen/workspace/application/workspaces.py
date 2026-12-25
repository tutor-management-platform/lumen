from pydantic import BaseModel, ConfigDict

from lumen.core.db.uow import UnitOfWork
from lumen.core.errors import ResourceNotFoundError
from lumen.core.schemas.pagination import PageResponse
from lumen.core.usecase import UseCase
from lumen.identity.application.ports import AccessClaims
from lumen.identity.domain.ports import UserRepository
from lumen.identity.domain.user import Role
from lumen.shared.domain.ids import TutorStudentId, UserId, WorkspaceId
from lumen.shared.domain.value_objects import Email, Money
from lumen.shared.pagination import PageRequest
from lumen.student.domain.ports import TutorStudentRepository
from lumen.workspace.domain.ports import WorkspaceMembershipRepository, WorkspaceRepository
from lumen.workspace.domain.workspace import Workspace, WorkspaceName, WorkspaceStatus


class CreateWorkspaceCommand(BaseModel):
    model_config = ConfigDict(extra="forbid")

    name: WorkspaceName
    description: str | None = None
    lesson_price: Money | None = None


class UpdateWorkspaceCommand(BaseModel):
    model_config = ConfigDict(extra="forbid")

    name: WorkspaceName | None = None
    description: str | None = None
    lesson_price: Money | None = None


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


class CreateWorkspaceUseCase:
    def __init__(self, uow: UnitOfWork, workspace_repo: WorkspaceRepository) -> None:
        self.uow = uow
        self.workspace_repo = workspace_repo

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


class UpdateWorkspaceUseCase:
    def __init__(self, uow: UnitOfWork, workspace_repo: WorkspaceRepository) -> None:
        self.uow = uow
        self.workspace_repo = workspace_repo

    async def __call__(
        self, tutor_id: UserId, workspace_id: WorkspaceId, command: UpdateWorkspaceCommand
    ) -> Workspace:
        workspace = await self.workspace_repo.get_by_id(workspace_id)
        if workspace is None or workspace.tutor_id != tutor_id:
            raise ResourceNotFoundError("Workspace", workspace_id)

        workspace.update(
            name=command.name if command.name is not None else workspace.name,
            description=command.description
            if command.description is not None
            else workspace.description,
            lesson_price=command.lesson_price
            if command.lesson_price is not None
            else workspace.lesson_price,
        )
        await self.workspace_repo.update(workspace)
        await self.uow.commit()

        return workspace


class GetWorkspaceUseCase:
    def __init__(self, workspace_repo: WorkspaceRepository) -> None:
        self.workspace_repo = workspace_repo

    async def __call__(self, tutor_id: UserId, workspace_id: WorkspaceId) -> Workspace:
        workspace = await self.workspace_repo.get_by_id(workspace_id)
        if workspace is None or workspace.tutor_id != tutor_id:
            raise ResourceNotFoundError("Workspace", workspace_id)

        return workspace


class GetAccessibleWorkspaceIdsUseCase:
    def __init__(
        self,
        workspace_repo: WorkspaceRepository,
        get_tutor_student_ids: UseCase[[UserId], list[TutorStudentId]],
    ) -> None:
        self.workspace_repo = workspace_repo
        self.get_tutor_student_ids = get_tutor_student_ids

    async def __call__(self, claims: AccessClaims) -> list[WorkspaceId]:
        if claims.role is Role.TUTOR:
            return await self.workspace_repo.get_workspace_ids_by_tutor(claims.user_id)
        tutor_student_ids = await self.get_tutor_student_ids(claims.user_id)
        return await self.workspace_repo.get_workspace_ids_by_members(tutor_student_ids)


class GetAccessibleWorkspaceUseCase:
    def __init__(
        self,
        workspace_repo: WorkspaceRepository,
        get_accessible_workspace_ids: GetAccessibleWorkspaceIdsUseCase,
    ) -> None:
        self.workspace_repo = workspace_repo
        self.get_accessible_workspace_ids = get_accessible_workspace_ids

    async def __call__(self, claims: AccessClaims, workspace_id: WorkspaceId) -> Workspace:
        workspace = (
            await self.workspace_repo.get_by_id(workspace_id)
            if workspace_id in await self.get_accessible_workspace_ids(claims)
            else None
        )
        if workspace is None:
            raise ResourceNotFoundError("Workspace", workspace_id)
        return workspace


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


class GetWorkspacesUseCase:
    def __init__(
        self,
        workspace_repo: WorkspaceRepository,
        get_accessible_workspace_ids: GetAccessibleWorkspaceIdsUseCase,
    ) -> None:
        self.workspace_repo = workspace_repo
        self.get_accessible_workspace_ids = get_accessible_workspace_ids

    async def __call__(
        self, claims: AccessClaims, status: WorkspaceStatus | None, page_request: PageRequest
    ) -> PageResponse[Workspace]:
        ids = await self.get_accessible_workspace_ids(claims)
        if not ids:
            return PageResponse.of([], page_request, 0)
        total = await self.workspace_repo.count_by_ids(ids, status)
        workspaces = await self.workspace_repo.list_by_ids(
            ids, status, page_request.limit, page_request.offset
        )
        return PageResponse.of(workspaces, page_request, total)


class ArchiveWorkspaceUseCase:
    def __init__(self, uow: UnitOfWork, workspace_repo: WorkspaceRepository) -> None:
        self.uow = uow
        self.workspace_repo = workspace_repo

    async def __call__(self, tutor_id: UserId, workspace_id: WorkspaceId) -> None:
        workspace = await self.workspace_repo.get_by_id(workspace_id)
        if workspace is None or workspace.tutor_id != tutor_id:
            raise ResourceNotFoundError("Workspace", workspace_id)

        workspace.archive()
        await self.workspace_repo.update(workspace)
        await self.uow.commit()


class ActivateWorkspaceUseCase:
    def __init__(self, uow: UnitOfWork, workspace_repo: WorkspaceRepository) -> None:
        self.uow = uow
        self.workspace_repo = workspace_repo

    async def __call__(self, tutor_id: UserId, workspace_id: WorkspaceId) -> None:
        workspace = await self.workspace_repo.get_by_id(workspace_id)
        if workspace is None or workspace.tutor_id != tutor_id:
            raise ResourceNotFoundError("Workspace", workspace_id)

        workspace.activate()
        await self.workspace_repo.update(workspace)
        await self.uow.commit()
