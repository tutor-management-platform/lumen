from typing import Annotated

from fastapi import Depends
from sqlalchemy.ext.asyncio import AsyncSession

from lumen.core.db.session import get_session, get_uow
from lumen.core.db.uow import UnitOfWork
from lumen.core.schemas.pagination import PageRequest, PageResponse
from lumen.core.usecase import UseCase
from lumen.identity.presentation.api import UserRepositoryDep
from lumen.material.presentation.api import (
    GetMaterialsByIdsUseCaseDep,
    GetMaterialUseCaseDep,
)
from lumen.shared.domain.ids import MaterialId, TutorStudentId, UserId, WorkspaceId
from lumen.student.presentation.api import TutorStudentRepositoryDep

# Workspace imports
from lumen.workspace.application.dto.workspace import (
    CreateWorkspaceCommand,
    UpdateWorkspaceCommand,
    WorkspaceMember,
)
from lumen.workspace.application.dto.workspace_material import WorkspaceMaterialEntry
from lumen.workspace.application.usecases import (
    ActivateWorkspaceUseCase,
    AddStudentToWorkspaceUseCase,
    ArchiveWorkspaceUseCase,
    AttachMaterialToWorkspaceUseCase,
    CreateWorkspaceUseCase,
    DetachMaterialFromWorkspaceUseCase,
    GetWorkspaceMaterialsUseCase,
    GetWorkspaceMembersUseCase,
    GetWorkspacesUseCase,
    GetWorkspaceUseCase,
    RemoveStudentFromWorkspaceUseCase,
    UpdateWorkspaceUseCase,
)

# Homework imports
from lumen.workspace.application.usecases.create_homework import CreateHomeworkUseCase
from lumen.workspace.application.usecases.delete_homework import DeleteHomeworkUseCase
from lumen.workspace.application.usecases.get_homeworks import GetHomeworksUseCase
from lumen.workspace.application.usecases.update_homework import UpdateHomeworkUseCase
from lumen.workspace.domain.entities import Workspace
from lumen.workspace.domain.enums import WorkspaceStatus
from lumen.workspace.domain.interfaces.repositories import (
    WorkspaceMaterialRepository,
    WorkspaceMembershipRepository,
    WorkspaceRepository,
)
from lumen.workspace.domain.interfaces.repositories.homework_repo import HomeworkRepository
from lumen.workspace.infrastructure.db.repositories import (
    SqlAlchemyWorkspaceMaterialRepository,
    SqlAlchemyWorkspaceMembershipRepository,
    SqlAlchemyWorkspaceRepository,
)
from lumen.workspace.infrastructure.db.repositories.homework_repo import (
    SQLAlchemyHomeworkRepository,
)

UowDep = Annotated[UnitOfWork, Depends(get_uow)]
SessionDep = Annotated[AsyncSession, Depends(get_session)]

# --------------------------------------------------------------------------------
# Repositories
# --------------------------------------------------------------------------------


def get_workspace_repository(session: SessionDep) -> WorkspaceRepository:
    return SqlAlchemyWorkspaceRepository(session)


def get_membership_repository(session: SessionDep) -> WorkspaceMembershipRepository:
    return SqlAlchemyWorkspaceMembershipRepository(session)


def get_workspace_material_repository(session: SessionDep) -> WorkspaceMaterialRepository:
    return SqlAlchemyWorkspaceMaterialRepository(session)


def get_homework_repository(session: SessionDep) -> HomeworkRepository:
    return SQLAlchemyHomeworkRepository(session)


WorkspaceRepositoryDep = Annotated[WorkspaceRepository, Depends(get_workspace_repository)]
MembershipRepositoryDep = Annotated[
    WorkspaceMembershipRepository, Depends(get_membership_repository)
]
WorkspaceMaterialRepositoryDep = Annotated[
    WorkspaceMaterialRepository, Depends(get_workspace_material_repository)
]
HomeworkRepositoryDep = Annotated[HomeworkRepository, Depends(get_homework_repository)]

# --------------------------------------------------------------------------------
# Workspace Use Cases
# --------------------------------------------------------------------------------


def get_create_workspace_use_case(
    uow: UowDep, workspace_repo: WorkspaceRepositoryDep
) -> CreateWorkspaceUseCase:
    return CreateWorkspaceUseCase(uow, workspace_repo)


CreateWorkspaceUseCaseDep = Annotated[
    UseCase[[UserId, CreateWorkspaceCommand], Workspace], Depends(get_create_workspace_use_case)
]


def get_update_workspace_use_case(
    uow: UowDep, workspace_repo: WorkspaceRepositoryDep
) -> UpdateWorkspaceUseCase:
    return UpdateWorkspaceUseCase(uow, workspace_repo)


UpdateWorkspaceUseCaseDep = Annotated[
    UseCase[[UserId, WorkspaceId, UpdateWorkspaceCommand], Workspace],
    Depends(get_update_workspace_use_case),
]


def get_workspace_use_case(workspace_repo: WorkspaceRepositoryDep) -> GetWorkspaceUseCase:
    return GetWorkspaceUseCase(workspace_repo)


GetWorkspaceUseCaseDep = Annotated[
    UseCase[[UserId, WorkspaceId], Workspace], Depends(get_workspace_use_case)
]


def get_workspaces_use_case(workspace_repo: WorkspaceRepositoryDep) -> GetWorkspacesUseCase:
    return GetWorkspacesUseCase(workspace_repo)


GetWorkspacesUseCaseDep = Annotated[
    UseCase[[UserId, WorkspaceStatus | None, PageRequest], PageResponse[Workspace]],
    Depends(get_workspaces_use_case),
]


def get_archive_workspace_use_case(
    uow: UowDep, workspace_repo: WorkspaceRepositoryDep
) -> ArchiveWorkspaceUseCase:
    return ArchiveWorkspaceUseCase(uow, workspace_repo)


ArchiveWorkspaceUseCaseDep = Annotated[
    UseCase[[UserId, WorkspaceId], None], Depends(get_archive_workspace_use_case)
]


def get_activate_workspace_use_case(
    uow: UowDep, workspace_repo: WorkspaceRepositoryDep
) -> ActivateWorkspaceUseCase:
    return ActivateWorkspaceUseCase(uow, workspace_repo)


ActivateWorkspaceUseCaseDep = Annotated[
    UseCase[[UserId, WorkspaceId], None], Depends(get_activate_workspace_use_case)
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
    UseCase[[UserId, WorkspaceId, TutorStudentId], None], Depends(get_remove_student_use_case)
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
    UseCase[[UserId, WorkspaceId], list[WorkspaceMember]], Depends(get_workspace_members_use_case)
]


def get_attach_material_use_case(
    uow: UowDep,
    workspace_repo: WorkspaceRepositoryDep,
    attachment_repo: WorkspaceMaterialRepositoryDep,
    get_material: GetMaterialUseCaseDep,
) -> AttachMaterialToWorkspaceUseCase:
    return AttachMaterialToWorkspaceUseCase(uow, workspace_repo, attachment_repo, get_material)


AttachMaterialToWorkspaceUseCaseDep = Annotated[
    UseCase[[UserId, WorkspaceId, MaterialId], WorkspaceMaterialEntry],
    Depends(get_attach_material_use_case),
]


def get_detach_material_use_case(
    uow: UowDep,
    workspace_repo: WorkspaceRepositoryDep,
    attachment_repo: WorkspaceMaterialRepositoryDep,
) -> DetachMaterialFromWorkspaceUseCase:
    return DetachMaterialFromWorkspaceUseCase(uow, workspace_repo, attachment_repo)


DetachMaterialFromWorkspaceUseCaseDep = Annotated[
    UseCase[[UserId, WorkspaceId, MaterialId], None], Depends(get_detach_material_use_case)
]


def get_workspace_materials_use_case(
    workspace_repo: WorkspaceRepositoryDep,
    attachment_repo: WorkspaceMaterialRepositoryDep,
    get_materials_by_ids: GetMaterialsByIdsUseCaseDep,
) -> GetWorkspaceMaterialsUseCase:
    return GetWorkspaceMaterialsUseCase(workspace_repo, attachment_repo, get_materials_by_ids)


WorkspaceMaterialsUseCaseDep = Annotated[
    UseCase[[UserId, WorkspaceId, PageRequest], PageResponse[WorkspaceMaterialEntry]],
    Depends(get_workspace_materials_use_case),
]


# --------------------------------------------------------------------------------
# Homework Use Cases
# --------------------------------------------------------------------------------


def get_create_homework_use_case(
    homework_repo: HomeworkRepositoryDep,
    workspace_repo: WorkspaceRepositoryDep,
    uow: UowDep,
) -> CreateHomeworkUseCase:
    return CreateHomeworkUseCase(homework_repo, workspace_repo, uow)


CreateHomeworkUseCaseDep = Annotated[CreateHomeworkUseCase, Depends(get_create_homework_use_case)]


def get_update_homework_use_case(
    homework_repo: HomeworkRepositoryDep,
    workspace_repo: WorkspaceRepositoryDep,
    uow: UowDep,
) -> UpdateHomeworkUseCase:
    return UpdateHomeworkUseCase(homework_repo, workspace_repo, uow)


UpdateHomeworkUseCaseDep = Annotated[UpdateHomeworkUseCase, Depends(get_update_homework_use_case)]


def get_delete_homework_use_case(
    homework_repo: HomeworkRepositoryDep,
    workspace_repo: WorkspaceRepositoryDep,
    uow: UowDep,
) -> DeleteHomeworkUseCase:
    return DeleteHomeworkUseCase(homework_repo, workspace_repo, uow)


DeleteHomeworkUseCaseDep = Annotated[DeleteHomeworkUseCase, Depends(get_delete_homework_use_case)]


def get_get_homeworks_use_case(
    homework_repo: HomeworkRepositoryDep,
    workspace_repo: WorkspaceRepositoryDep,
) -> GetHomeworksUseCase:
    return GetHomeworksUseCase(homework_repo, workspace_repo)


GetHomeworksUseCaseDep = Annotated[GetHomeworksUseCase, Depends(get_get_homeworks_use_case)]
