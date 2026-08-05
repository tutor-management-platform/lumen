from typing import Annotated

from fastapi import Depends
from sqlalchemy.ext.asyncio import AsyncSession

from lumen.core.db.session import get_session
from lumen.identity.presentation.api import IdentityQueryServiceDep
from lumen.student.presentation.api import StudentRosterQueryServiceDep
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
from lumen.workspace.domain.interfaces.repositories import (
    WorkspaceMembershipRepository,
    WorkspaceRepository,
)
from lumen.workspace.infrastructure.db.repositories import (
    SqlAlchemyWorkspaceMembershipRepository,
    SqlAlchemyWorkspaceRepository,
)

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
    workspace_repo: WorkspaceRepositoryDep,
) -> CreateWorkspaceUseCase:
    return CreateWorkspaceUseCase(workspace_repo)


def get_update_workspace_use_case(
    workspace_repo: WorkspaceRepositoryDep,
) -> UpdateWorkspaceUseCase:
    return UpdateWorkspaceUseCase(workspace_repo)


def get_workspace_use_case(workspace_repo: WorkspaceRepositoryDep) -> GetWorkspaceUseCase:
    return GetWorkspaceUseCase(workspace_repo)


def get_workspaces_use_case(workspace_repo: WorkspaceRepositoryDep) -> GetWorkspacesUseCase:
    return GetWorkspacesUseCase(workspace_repo)


def get_archive_workspace_use_case(
    workspace_repo: WorkspaceRepositoryDep,
) -> ArchiveWorkspaceUseCase:
    return ArchiveWorkspaceUseCase(workspace_repo)


def get_activate_workspace_use_case(
    workspace_repo: WorkspaceRepositoryDep,
) -> ActivateWorkspaceUseCase:
    return ActivateWorkspaceUseCase(workspace_repo)


def get_add_student_use_case(
    workspace_repo: WorkspaceRepositoryDep,
    membership_repo: MembershipRepositoryDep,
    roster_query_service: StudentRosterQueryServiceDep,
    identity_query_service: IdentityQueryServiceDep,
) -> AddStudentToWorkspaceUseCase:
    return AddStudentToWorkspaceUseCase(
        workspace_repo, membership_repo, roster_query_service, identity_query_service
    )


def get_remove_student_use_case(
    workspace_repo: WorkspaceRepositoryDep, membership_repo: MembershipRepositoryDep
) -> RemoveStudentFromWorkspaceUseCase:
    return RemoveStudentFromWorkspaceUseCase(workspace_repo, membership_repo)


def get_workspace_members_use_case(
    workspace_repo: WorkspaceRepositoryDep,
    membership_repo: MembershipRepositoryDep,
    identity_query_service: IdentityQueryServiceDep,
) -> GetWorkspaceMembersUseCase:
    return GetWorkspaceMembersUseCase(workspace_repo, membership_repo, identity_query_service)
