from typing import Annotated

from fastapi import Depends
from sqlalchemy.ext.asyncio import AsyncSession

from lumen.core.db.session import get_session, get_uow
from lumen.core.db.uow import UnitOfWork
from lumen.core.schemas.pagination import PageRequest, PageResponse
from lumen.core.usecase import UseCase
from lumen.identity.presentation.api import UserRepositoryDep
from lumen.shared.domain.ids import TutorStudentId, UserId, WorkspaceId
from lumen.student.presentation.api import TutorStudentRepositoryDep
from lumen.workspace.application.dto.workspace import (
    CreateWorkspaceCommand,
    UpdateWorkspaceCommand,
    WorkspaceMember,
)
from lumen.workspace.application.usecases import (
    ActivateWorkspaceUseCase,
    AddStudentToWorkspaceUseCase,
    ArchiveWorkspaceUseCase,
    CreateWorkspaceUseCase,
    GetWorkspaceMembersUseCase,
    GetWorkspacesUseCase,
    GetWorkspaceUseCase,
    RemoveStudentFromWorkspaceUseCase,
    UpdateWorkspaceUseCase,
)
from lumen.workspace.domain.entities import Workspace
from lumen.workspace.domain.enums import WorkspaceStatus
from lumen.workspace.domain.interfaces.repositories import (
    WorkspaceMembershipRepository,
    WorkspaceRepository,
)
from lumen.workspace.infrastructure.db.repositories import (
    SqlAlchemyWorkspaceMembershipRepository,
    SqlAlchemyWorkspaceRepository,
)

UowDep = Annotated[UnitOfWork, Depends(get_uow)]
SessionDep = Annotated[AsyncSession, Depends(get_session)]


def get_workspace_repository(session: SessionDep) -> WorkspaceRepository:
    return SqlAlchemyWorkspaceRepository(session)


def get_membership_repository(session: SessionDep) -> WorkspaceMembershipRepository:
    return SqlAlchemyWorkspaceMembershipRepository(session)


WorkspaceRepositoryDep = Annotated[WorkspaceRepository, Depends(get_workspace_repository)]
MembershipRepositoryDep = Annotated[
    WorkspaceMembershipRepository, Depends(get_membership_repository)
]


def get_create_workspace_use_case(
    uow: UowDep,
    workspace_repo: WorkspaceRepositoryDep,
) -> CreateWorkspaceUseCase:
    return CreateWorkspaceUseCase(uow, workspace_repo)


CreateWorkspaceUseCaseDep = Annotated[
    UseCase[[UserId, CreateWorkspaceCommand], Workspace],
    Depends(get_create_workspace_use_case),
]


def get_update_workspace_use_case(
    uow: UowDep,
    workspace_repo: WorkspaceRepositoryDep,
) -> UpdateWorkspaceUseCase:
    return UpdateWorkspaceUseCase(uow, workspace_repo)


UpdateWorkspaceUseCaseDep = Annotated[
    UseCase[[UserId, WorkspaceId, UpdateWorkspaceCommand], Workspace],
    Depends(get_update_workspace_use_case),
]


def get_workspace_use_case(workspace_repo: WorkspaceRepositoryDep) -> GetWorkspaceUseCase:
    return GetWorkspaceUseCase(workspace_repo)


GetWorkspaceUseCaseDep = Annotated[
    UseCase[[UserId, WorkspaceId], Workspace],
    Depends(get_workspace_use_case),
]


def get_workspaces_use_case(workspace_repo: WorkspaceRepositoryDep) -> GetWorkspacesUseCase:
    return GetWorkspacesUseCase(workspace_repo)


GetWorkspacesUseCaseDep = Annotated[
    UseCase[[UserId, WorkspaceStatus | None, PageRequest], PageResponse[Workspace]],
    Depends(get_workspaces_use_case),
]


def get_archive_workspace_use_case(
    uow: UowDep,
    workspace_repo: WorkspaceRepositoryDep,
) -> ArchiveWorkspaceUseCase:
    return ArchiveWorkspaceUseCase(uow, workspace_repo)


ArchiveWorkspaceUseCaseDep = Annotated[
    UseCase[[UserId, WorkspaceId], None],
    Depends(get_archive_workspace_use_case),
]


def get_activate_workspace_use_case(
    uow: UowDep,
    workspace_repo: WorkspaceRepositoryDep,
) -> ActivateWorkspaceUseCase:
    return ActivateWorkspaceUseCase(uow, workspace_repo)


ActivateWorkspaceUseCaseDep = Annotated[
    UseCase[[UserId, WorkspaceId], None],
    Depends(get_activate_workspace_use_case),
]


def get_add_student_use_case(
    uow: UowDep,
    workspace_repo: WorkspaceRepositoryDep,
    membership_repo: MembershipRepositoryDep,
    tutor_student_repo: TutorStudentRepositoryDep,
    user_repo: UserRepositoryDep,
) -> AddStudentToWorkspaceUseCase:
    return AddStudentToWorkspaceUseCase(
        uow, workspace_repo, membership_repo, tutor_student_repo, user_repo
    )


AddStudentToWorkspaceUseCaseDep = Annotated[
    UseCase[[UserId, WorkspaceId, TutorStudentId], WorkspaceMember],
    Depends(get_add_student_use_case),
]


def get_remove_student_use_case(
    uow: UowDep,
    workspace_repo: WorkspaceRepositoryDep,
    membership_repo: MembershipRepositoryDep,
) -> RemoveStudentFromWorkspaceUseCase:
    return RemoveStudentFromWorkspaceUseCase(uow, workspace_repo, membership_repo)


RemoveStudentFromWorkspaceUseCaseDep = Annotated[
    UseCase[[UserId, WorkspaceId, TutorStudentId], None],
    Depends(get_remove_student_use_case),
]


def get_workspace_members_use_case(
    workspace_repo: WorkspaceRepositoryDep,
    membership_repo: MembershipRepositoryDep,
    tutor_student_repo: TutorStudentRepositoryDep,
    user_repo: UserRepositoryDep,
) -> GetWorkspaceMembersUseCase:
    return GetWorkspaceMembersUseCase(
        workspace_repo, membership_repo, tutor_student_repo, user_repo
    )


WorkspaceMembersUseCaseDep = Annotated[
    UseCase[[UserId, WorkspaceId], list[WorkspaceMember]],
    Depends(get_workspace_members_use_case),
]
