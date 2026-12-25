from typing import Annotated

from fastapi import Depends

from lumen.core.schemas.pagination import PageResponse
from lumen.core.usecase import UseCase
from lumen.identity.application.ports import AccessClaims
from lumen.identity.presentation import UserRepositoryDep
from lumen.material.presentation import GetMaterialsByIdsUseCaseDep, GetMaterialUseCaseDep
from lumen.shared.domain.ids import MaterialId, TutorStudentId, UserId, WorkspaceId
from lumen.shared.pagination import PageRequest
from lumen.student.presentation import (
    GetTutorStudentIdsByStudentUseCaseDep,
    TutorStudentRepositoryDep,
)
from lumen.workspace.application.materials import (
    AttachMaterialToWorkspaceUseCase,
    DetachMaterialFromWorkspaceUseCase,
    GetWorkspaceMaterialsUseCase,
    WorkspaceMaterialEntry,
)
from lumen.workspace.application.members import (
    AddStudentToWorkspaceUseCase,
    GetMembershipHistoryUseCase,
    GetWorkspaceMembersUseCase,
    RemoveStudentFromWorkspaceUseCase,
    WorkspaceMember,
)
from lumen.workspace.application.workspaces import (
    ActivateWorkspaceUseCase,
    ArchiveWorkspaceUseCase,
    CreateWorkspaceCommand,
    CreateWorkspaceUseCase,
    GetAccessibleWorkspaceIdsUseCase,
    GetAccessibleWorkspaceUseCase,
    GetStudentWorkspaceUseCase,
    GetWorkspacesUseCase,
    GetWorkspaceUseCase,
    UpdateWorkspaceCommand,
    UpdateWorkspaceUseCase,
)
from lumen.workspace.domain.workspace import Workspace, WorkspaceMembership, WorkspaceStatus
from lumen.workspace.presentation.dependencies.adapters import (
    HomeworkSubmissionRepositoryDep,
    MembershipRepositoryDep,
    UowDep,
    WorkspaceMaterialRepositoryDep,
    WorkspaceRepositoryDep,
)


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


def get_accessible_workspace_ids_use_case(
    workspace_repo: WorkspaceRepositoryDep,
    get_tutor_student_ids: GetTutorStudentIdsByStudentUseCaseDep,
) -> GetAccessibleWorkspaceIdsUseCase:
    return GetAccessibleWorkspaceIdsUseCase(workspace_repo, get_tutor_student_ids)


GetAccessibleWorkspaceIdsUseCaseDep = Annotated[
    GetAccessibleWorkspaceIdsUseCase, Depends(get_accessible_workspace_ids_use_case)
]


def get_accessible_workspace_use_case(
    workspace_repo: WorkspaceRepositoryDep,
    get_accessible_workspace_ids: GetAccessibleWorkspaceIdsUseCaseDep,
) -> GetAccessibleWorkspaceUseCase:
    return GetAccessibleWorkspaceUseCase(workspace_repo, get_accessible_workspace_ids)


GetAccessibleWorkspaceUseCaseDep = Annotated[
    GetAccessibleWorkspaceUseCase, Depends(get_accessible_workspace_use_case)
]


def get_student_workspace_use_case(
    get_accessible_workspace: GetAccessibleWorkspaceUseCaseDep,
    membership_repo: MembershipRepositoryDep,
    tutor_student_repo: TutorStudentRepositoryDep,
    user_repo: UserRepositoryDep,
) -> GetStudentWorkspaceUseCase:
    return GetStudentWorkspaceUseCase(
        get_accessible_workspace, membership_repo, tutor_student_repo, user_repo
    )


GetStudentWorkspaceUseCaseDep = Annotated[
    GetStudentWorkspaceUseCase, Depends(get_student_workspace_use_case)
]


def get_workspaces_use_case(
    workspace_repo: WorkspaceRepositoryDep,
    get_accessible_workspace_ids: GetAccessibleWorkspaceIdsUseCaseDep,
) -> GetWorkspacesUseCase:
    return GetWorkspacesUseCase(workspace_repo, get_accessible_workspace_ids)


GetWorkspacesUseCaseDep = Annotated[
    UseCase[[AccessClaims, WorkspaceStatus | None, PageRequest], PageResponse[Workspace]],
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
    submission_repo: HomeworkSubmissionRepositoryDep,
) -> RemoveStudentFromWorkspaceUseCase:
    return RemoveStudentFromWorkspaceUseCase(uow, workspace_repo, membership_repo, submission_repo)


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
    GetWorkspaceMembersUseCase, Depends(get_workspace_members_use_case)
]


def get_membership_history_use_case(
    membership_repo: MembershipRepositoryDep,
) -> GetMembershipHistoryUseCase:
    return GetMembershipHistoryUseCase(membership_repo)


MembershipHistoryUseCaseDep = Annotated[
    UseCase[[UserId], list[WorkspaceMembership]],
    Depends(get_membership_history_use_case),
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
