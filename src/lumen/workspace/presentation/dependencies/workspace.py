from typing import Annotated

from fastapi import Depends

from lumen.core.deps import UowDep
from lumen.core.outbox.deps import OutboxDep
from lumen.identity.presentation import UserRepositoryDep
from lumen.material.presentation import (
    GetMaterialDownloadUrlUseCaseDep,
    GetMaterialsByIdsUseCaseDep,
    GetMaterialUseCaseDep,
)
from lumen.student.presentation import (
    GetTutorStudentIdsByStudentUseCaseDep,
    TutorStudentRepositoryDep,
)
from lumen.workspace.application.materials import (
    AttachMaterialToWorkspaceUseCase,
    DetachMaterialFromWorkspaceUseCase,
    GetWorkspaceMaterialDownloadUrlUseCase,
    GetWorkspaceMaterialsUseCase,
)
from lumen.workspace.application.members import (
    AddStudentToWorkspaceUseCase,
    GetMembershipHistoryUseCase,
    GetWorkspaceMembersUseCase,
    RemoveStudentFromWorkspaceUseCase,
)
from lumen.workspace.application.workspaces import (
    ActivateWorkspaceUseCase,
    ArchiveWorkspaceUseCase,
    CreateWorkspaceUseCase,
    GetAccessibleWorkspaceUseCase,
    GetStudentWorkspaceUseCase,
    GetWorkspacesUseCase,
    GetWorkspaceUseCase,
    UpdateWorkspaceUseCase,
    WorkspaceService,
)
from lumen.workspace.presentation.dependencies.adapters import (
    HomeworkRepositoryDep,
    HomeworkSubmissionRepositoryDep,
    MembershipRepositoryDep,
    WorkspaceMaterialRepositoryDep,
    WorkspaceRepositoryDep,
)


def get_workspace_service(
    workspace_repo: WorkspaceRepositoryDep,
    homework_repo: HomeworkRepositoryDep,
    submission_repo: HomeworkSubmissionRepositoryDep,
    outbox: OutboxDep,
) -> WorkspaceService:
    return WorkspaceService(workspace_repo, homework_repo, submission_repo, outbox)


WorkspaceServiceDep = Annotated[WorkspaceService, Depends(get_workspace_service)]


def get_create_workspace_use_case(
    uow: UowDep, workspace_repo: WorkspaceRepositoryDep
) -> CreateWorkspaceUseCase:
    return CreateWorkspaceUseCase(uow, workspace_repo)


CreateWorkspaceUseCaseDep = Annotated[
    CreateWorkspaceUseCase, Depends(get_create_workspace_use_case)
]


def get_update_workspace_use_case(
    uow: UowDep, workspace_repo: WorkspaceRepositoryDep
) -> UpdateWorkspaceUseCase:
    return UpdateWorkspaceUseCase(uow, workspace_repo)


UpdateWorkspaceUseCaseDep = Annotated[
    UpdateWorkspaceUseCase, Depends(get_update_workspace_use_case)
]


def get_workspace_use_case(workspace_repo: WorkspaceRepositoryDep) -> GetWorkspaceUseCase:
    return GetWorkspaceUseCase(workspace_repo)


GetWorkspaceUseCaseDep = Annotated[GetWorkspaceUseCase, Depends(get_workspace_use_case)]


def get_accessible_workspace_use_case(
    workspace_repo: WorkspaceRepositoryDep,
    get_tutor_student_ids: GetTutorStudentIdsByStudentUseCaseDep,
) -> GetAccessibleWorkspaceUseCase:
    return GetAccessibleWorkspaceUseCase(workspace_repo, get_tutor_student_ids)


GetAccessibleWorkspaceUseCaseDep = Annotated[
    GetAccessibleWorkspaceUseCase, Depends(get_accessible_workspace_use_case)
]


def get_student_workspace_use_case(
    workspace_repo: WorkspaceRepositoryDep,
    membership_repo: MembershipRepositoryDep,
    tutor_student_repo: TutorStudentRepositoryDep,
    user_repo: UserRepositoryDep,
    get_tutor_student_ids: GetTutorStudentIdsByStudentUseCaseDep,
) -> GetStudentWorkspaceUseCase:
    return GetStudentWorkspaceUseCase(
        workspace_repo, membership_repo, tutor_student_repo, user_repo, get_tutor_student_ids
    )


GetStudentWorkspaceUseCaseDep = Annotated[
    GetStudentWorkspaceUseCase, Depends(get_student_workspace_use_case)
]


def get_workspaces_use_case(
    workspace_repo: WorkspaceRepositoryDep,
    get_tutor_student_ids: GetTutorStudentIdsByStudentUseCaseDep,
) -> GetWorkspacesUseCase:
    return GetWorkspacesUseCase(workspace_repo, get_tutor_student_ids)


GetWorkspacesUseCaseDep = Annotated[GetWorkspacesUseCase, Depends(get_workspaces_use_case)]


def get_archive_workspace_use_case(
    uow: UowDep, workspace_repo: WorkspaceRepositoryDep
) -> ArchiveWorkspaceUseCase:
    return ArchiveWorkspaceUseCase(uow, workspace_repo)


ArchiveWorkspaceUseCaseDep = Annotated[
    ArchiveWorkspaceUseCase, Depends(get_archive_workspace_use_case)
]


def get_activate_workspace_use_case(
    uow: UowDep, workspace_repo: WorkspaceRepositoryDep
) -> ActivateWorkspaceUseCase:
    return ActivateWorkspaceUseCase(uow, workspace_repo)


ActivateWorkspaceUseCaseDep = Annotated[
    ActivateWorkspaceUseCase, Depends(get_activate_workspace_use_case)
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
    AddStudentToWorkspaceUseCase, Depends(get_add_student_use_case)
]


def get_remove_student_use_case(
    uow: UowDep,
    workspace_repo: WorkspaceRepositoryDep,
    membership_repo: MembershipRepositoryDep,
    submission_repo: HomeworkSubmissionRepositoryDep,
) -> RemoveStudentFromWorkspaceUseCase:
    return RemoveStudentFromWorkspaceUseCase(uow, workspace_repo, membership_repo, submission_repo)


RemoveStudentFromWorkspaceUseCaseDep = Annotated[
    RemoveStudentFromWorkspaceUseCase, Depends(get_remove_student_use_case)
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


GetWorkspaceMembersUseCaseDep = Annotated[
    GetWorkspaceMembersUseCase, Depends(get_workspace_members_use_case)
]


def get_membership_history_use_case(
    membership_repo: MembershipRepositoryDep,
) -> GetMembershipHistoryUseCase:
    return GetMembershipHistoryUseCase(membership_repo)


GetMembershipHistoryUseCaseDep = Annotated[
    GetMembershipHistoryUseCase, Depends(get_membership_history_use_case)
]


def get_attach_material_use_case(
    uow: UowDep,
    workspace_repo: WorkspaceRepositoryDep,
    attachment_repo: WorkspaceMaterialRepositoryDep,
    get_material: GetMaterialUseCaseDep,
) -> AttachMaterialToWorkspaceUseCase:
    return AttachMaterialToWorkspaceUseCase(uow, workspace_repo, attachment_repo, get_material)


AttachMaterialToWorkspaceUseCaseDep = Annotated[
    AttachMaterialToWorkspaceUseCase, Depends(get_attach_material_use_case)
]


def get_detach_material_use_case(
    uow: UowDep,
    workspace_repo: WorkspaceRepositoryDep,
    attachment_repo: WorkspaceMaterialRepositoryDep,
) -> DetachMaterialFromWorkspaceUseCase:
    return DetachMaterialFromWorkspaceUseCase(uow, workspace_repo, attachment_repo)


DetachMaterialFromWorkspaceUseCaseDep = Annotated[
    DetachMaterialFromWorkspaceUseCase, Depends(get_detach_material_use_case)
]


def get_workspace_materials_use_case(
    attachment_repo: WorkspaceMaterialRepositoryDep,
    get_accessible_workspace: GetAccessibleWorkspaceUseCaseDep,
    get_materials_by_ids: GetMaterialsByIdsUseCaseDep,
) -> GetWorkspaceMaterialsUseCase:
    return GetWorkspaceMaterialsUseCase(
        attachment_repo, get_accessible_workspace, get_materials_by_ids
    )


GetWorkspaceMaterialsUseCaseDep = Annotated[
    GetWorkspaceMaterialsUseCase, Depends(get_workspace_materials_use_case)
]


def get_workspace_material_download_url_use_case(
    attachment_repo: WorkspaceMaterialRepositoryDep,
    get_accessible_workspace: GetAccessibleWorkspaceUseCaseDep,
    get_material_download_url: GetMaterialDownloadUrlUseCaseDep,
) -> GetWorkspaceMaterialDownloadUrlUseCase:
    return GetWorkspaceMaterialDownloadUrlUseCase(
        attachment_repo, get_accessible_workspace, get_material_download_url
    )


GetWorkspaceMaterialDownloadUrlUseCaseDep = Annotated[
    GetWorkspaceMaterialDownloadUrlUseCase, Depends(get_workspace_material_download_url_use_case)
]
