from typing import Annotated
from uuid import UUID

from fastapi import Depends
from sqlalchemy.ext.asyncio import AsyncSession

from lumen.core.db.session import get_session, get_uow
from lumen.core.db.uow import UnitOfWork
from lumen.core.schemas.pagination import PageRequest, PageResponse
from lumen.core.storage import PresignedUpload
from lumen.core.storage.deps import FileStorageDep
from lumen.core.usecase import UseCase
from lumen.identity.domain.interfaces.security import AccessClaims
from lumen.identity.presentation.api import UserRepositoryDep
from lumen.material.presentation.api import (
    GetMaterialsByIdsUseCaseDep,
    GetMaterialUseCaseDep,
)
from lumen.shared.domain.ids import (
    HomeworkId,
    HomeworkSubmissionId,
    MaterialId,
    SubmissionAttachmentId,
    TutorStudentId,
    UserId,
    WorkspaceId,
)
from lumen.student.presentation.api import (
    GetTutorStudentIdsByStudentUseCaseDep,
    TutorStudentRepositoryDep,
)
from lumen.workspace.application.dto import (
    AddSubmissionAttachmentCommand,
    AttachToHomeworkCommand,
    GradeSubmissionCommand,
    HomeworkAttachmentEntry,
    HomeworkSubmissionEntry,
    ReserveUploadCommand,
    SubmissionView,
    SubmitHomeworkCommand,
)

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
    GetAccessibleWorkspaceIdsUseCase,
    GetAccessibleWorkspaceUseCase,
    GetMembershipHistoryUseCase,
    GetStudentWorkspaceUseCase,
    GetWorkspaceMaterialsUseCase,
    GetWorkspaceMembersUseCase,
    GetWorkspacesUseCase,
    GetWorkspaceUseCase,
    RemoveStudentFromWorkspaceUseCase,
    UpdateWorkspaceUseCase,
)
from lumen.workspace.application.usecases.add_submission_attachment import (
    AddSubmissionAttachmentUseCase,
)
from lumen.workspace.application.usecases.attach_material_to_homework import (
    AttachMaterialToHomeworkUseCase,
)
from lumen.workspace.application.usecases.attach_to_homework import AttachToHomeworkUseCase

# Homework imports
from lumen.workspace.application.usecases.create_homework import CreateHomeworkUseCase
from lumen.workspace.application.usecases.delete_homework import DeleteHomeworkUseCase
from lumen.workspace.application.usecases.detach_from_homework import DetachFromHomeworkUseCase
from lumen.workspace.application.usecases.get_homework_attachment_download_url import (
    GetHomeworkAttachmentDownloadUrlUseCase,
)
from lumen.workspace.application.usecases.get_homework_attachments import (
    GetHomeworkAttachmentsUseCase,
)
from lumen.workspace.application.usecases.get_homework_submission import (
    GetHomeworkSubmissionUseCase,
)
from lumen.workspace.application.usecases.get_homework_submissions import (
    GetHomeworkSubmissionsUseCase,
)
from lumen.workspace.application.usecases.get_homeworks import GetHomeworksUseCase
from lumen.workspace.application.usecases.get_owned_homework import GetOwnedHomeworkUseCase
from lumen.workspace.application.usecases.get_readable_homework import GetReadableHomeworkUseCase
from lumen.workspace.application.usecases.get_reviewable_attachment_download_url import (
    GetReviewableAttachmentDownloadUrlUseCase,
)
from lumen.workspace.application.usecases.get_reviewable_submission import (
    GetReviewableSubmissionUseCase,
)
from lumen.workspace.application.usecases.get_student_homework import GetStudentHomeworkUseCase
from lumen.workspace.application.usecases.get_submission_attachment_download_url import (
    GetSubmissionAttachmentDownloadUrlUseCase,
)
from lumen.workspace.application.usecases.grade_submission import GradeSubmissionUseCase
from lumen.workspace.application.usecases.open_submission import OpenSubmissionUseCase
from lumen.workspace.application.usecases.remove_submission_attachment import (
    RemoveSubmissionAttachmentUseCase,
)
from lumen.workspace.application.usecases.reserve_homework_upload import (
    ReserveHomeworkUploadUseCase,
)
from lumen.workspace.application.usecases.reserve_submission_upload import (
    ReserveSubmissionUploadUseCase,
)
from lumen.workspace.application.usecases.submit_homework import SubmitHomeworkUseCase
from lumen.workspace.application.usecases.update_homework import UpdateHomeworkUseCase
from lumen.workspace.domain.entities import SubmissionAttachment, Workspace, WorkspaceMembership
from lumen.workspace.domain.enums import WorkspaceStatus
from lumen.workspace.domain.interfaces.repositories import (
    HomeworkAttachmentRepository,
    HomeworkMaterialRepository,
    HomeworkSubmissionRepository,
    WorkspaceMaterialRepository,
    WorkspaceMembershipRepository,
    WorkspaceRepository,
)
from lumen.workspace.domain.interfaces.repositories.homework_repo import HomeworkRepository
from lumen.workspace.infrastructure.db.repositories import (
    SqlAlchemyHomeworkAttachmentRepository,
    SqlAlchemyHomeworkMaterialRepository,
    SqlAlchemyHomeworkSubmissionRepository,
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


def get_homework_submission_repository(session: SessionDep) -> HomeworkSubmissionRepository:
    return SqlAlchemyHomeworkSubmissionRepository(session)


HomeworkSubmissionRepositoryDep = Annotated[
    HomeworkSubmissionRepository, Depends(get_homework_submission_repository)
]


def get_homework_attachment_repository(session: SessionDep) -> HomeworkAttachmentRepository:
    return SqlAlchemyHomeworkAttachmentRepository(session)


def get_homework_material_repository(session: SessionDep) -> HomeworkMaterialRepository:
    return SqlAlchemyHomeworkMaterialRepository(session)


HomeworkAttachmentRepositoryDep = Annotated[
    HomeworkAttachmentRepository, Depends(get_homework_attachment_repository)
]
HomeworkMaterialRepositoryDep = Annotated[
    HomeworkMaterialRepository, Depends(get_homework_material_repository)
]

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
    storage: FileStorageDep,
) -> DeleteHomeworkUseCase:
    return DeleteHomeworkUseCase(homework_repo, workspace_repo, uow, storage)


DeleteHomeworkUseCaseDep = Annotated[DeleteHomeworkUseCase, Depends(get_delete_homework_use_case)]


def get_get_homeworks_use_case(
    homework_repo: HomeworkRepositoryDep,
    get_accessible_workspace_ids: GetAccessibleWorkspaceIdsUseCaseDep,
) -> GetHomeworksUseCase:
    return GetHomeworksUseCase(homework_repo, get_accessible_workspace_ids)


GetHomeworksUseCaseDep = Annotated[GetHomeworksUseCase, Depends(get_get_homeworks_use_case)]


# --------------------------------------------------------------------------------
# Homework Attachment Use Cases
# --------------------------------------------------------------------------------


def get_owned_homework_use_case(
    homework_repo: HomeworkRepositoryDep, workspace_repo: WorkspaceRepositoryDep
) -> GetOwnedHomeworkUseCase:
    return GetOwnedHomeworkUseCase(homework_repo, workspace_repo)


GetOwnedHomeworkUseCaseDep = Annotated[
    GetOwnedHomeworkUseCase, Depends(get_owned_homework_use_case)
]


def get_student_homework_use_case(
    homework_repo: HomeworkRepositoryDep,
    workspace_repo: WorkspaceRepositoryDep,
    membership_repo: MembershipRepositoryDep,
    get_tutor_student_ids: GetTutorStudentIdsByStudentUseCaseDep,
) -> GetStudentHomeworkUseCase:
    return GetStudentHomeworkUseCase(
        homework_repo, workspace_repo, membership_repo, get_tutor_student_ids
    )


GetStudentHomeworkUseCaseDep = Annotated[
    GetStudentHomeworkUseCase, Depends(get_student_homework_use_case)
]


def get_readable_homework_use_case(
    get_owned_homework: GetOwnedHomeworkUseCaseDep,
    get_student_homework: GetStudentHomeworkUseCaseDep,
) -> GetReadableHomeworkUseCase:
    return GetReadableHomeworkUseCase(get_owned_homework, get_student_homework)


GetReadableHomeworkUseCaseDep = Annotated[
    GetReadableHomeworkUseCase, Depends(get_readable_homework_use_case)
]


def get_attach_to_homework_use_case(
    uow: UowDep,
    attachment_repo: HomeworkAttachmentRepositoryDep,
    storage: FileStorageDep,
    get_owned_homework: GetOwnedHomeworkUseCaseDep,
) -> AttachToHomeworkUseCase:
    return AttachToHomeworkUseCase(uow, attachment_repo, storage, get_owned_homework)


AttachToHomeworkUseCaseDep = Annotated[
    UseCase[[UserId, HomeworkId, AttachToHomeworkCommand], HomeworkAttachmentEntry],
    Depends(get_attach_to_homework_use_case),
]


def get_reserve_homework_upload_use_case(
    storage: FileStorageDep, get_owned_homework: GetOwnedHomeworkUseCaseDep
) -> ReserveHomeworkUploadUseCase:
    return ReserveHomeworkUploadUseCase(storage, get_owned_homework)


ReserveHomeworkUploadUseCaseDep = Annotated[
    UseCase[[UserId, HomeworkId, ReserveUploadCommand], PresignedUpload],
    Depends(get_reserve_homework_upload_use_case),
]


def get_attach_material_to_homework_use_case(
    uow: UowDep,
    homework_material_repo: HomeworkMaterialRepositoryDep,
    get_owned_homework: GetOwnedHomeworkUseCaseDep,
    get_material: GetMaterialUseCaseDep,
) -> AttachMaterialToHomeworkUseCase:
    return AttachMaterialToHomeworkUseCase(
        uow, homework_material_repo, get_owned_homework, get_material
    )


AttachMaterialToHomeworkUseCaseDep = Annotated[
    UseCase[[UserId, HomeworkId, MaterialId], HomeworkAttachmentEntry],
    Depends(get_attach_material_to_homework_use_case),
]


def get_homework_attachments_use_case(
    attachment_repo: HomeworkAttachmentRepositoryDep,
    homework_material_repo: HomeworkMaterialRepositoryDep,
    get_readable_homework: GetReadableHomeworkUseCaseDep,
    get_materials_by_ids: GetMaterialsByIdsUseCaseDep,
) -> GetHomeworkAttachmentsUseCase:
    return GetHomeworkAttachmentsUseCase(
        attachment_repo, homework_material_repo, get_readable_homework, get_materials_by_ids
    )


GetHomeworkAttachmentsUseCaseDep = Annotated[
    UseCase[[AccessClaims, HomeworkId], list[HomeworkAttachmentEntry]],
    Depends(get_homework_attachments_use_case),
]


def get_homework_attachment_download_url_use_case(
    attachment_repo: HomeworkAttachmentRepositoryDep,
    homework_material_repo: HomeworkMaterialRepositoryDep,
    storage: FileStorageDep,
    get_readable_homework: GetReadableHomeworkUseCaseDep,
    get_materials_by_ids: GetMaterialsByIdsUseCaseDep,
) -> GetHomeworkAttachmentDownloadUrlUseCase:
    return GetHomeworkAttachmentDownloadUrlUseCase(
        attachment_repo,
        homework_material_repo,
        storage,
        get_readable_homework,
        get_materials_by_ids,
    )


GetHomeworkAttachmentDownloadUrlUseCaseDep = Annotated[
    UseCase[[AccessClaims, HomeworkId, UUID], str],
    Depends(get_homework_attachment_download_url_use_case),
]


def get_detach_from_homework_use_case(
    uow: UowDep,
    attachment_repo: HomeworkAttachmentRepositoryDep,
    homework_material_repo: HomeworkMaterialRepositoryDep,
    storage: FileStorageDep,
    get_owned_homework: GetOwnedHomeworkUseCaseDep,
) -> DetachFromHomeworkUseCase:
    return DetachFromHomeworkUseCase(
        uow, attachment_repo, homework_material_repo, storage, get_owned_homework
    )


DetachFromHomeworkUseCaseDep = Annotated[
    UseCase[[UserId, HomeworkId, UUID], None], Depends(get_detach_from_homework_use_case)
]


# --------------------------------------------------------------------------------
# Homework Submission Use Cases
# --------------------------------------------------------------------------------


def get_open_submission_use_case(
    submission_repo: HomeworkSubmissionRepositoryDep,
) -> OpenSubmissionUseCase:
    return OpenSubmissionUseCase(submission_repo)


OpenSubmissionUseCaseDep = Annotated[OpenSubmissionUseCase, Depends(get_open_submission_use_case)]


def get_add_submission_attachment_use_case(
    uow: UowDep,
    submission_repo: HomeworkSubmissionRepositoryDep,
    storage: FileStorageDep,
    get_student_homework: GetStudentHomeworkUseCaseDep,
    open_submission: OpenSubmissionUseCaseDep,
) -> AddSubmissionAttachmentUseCase:
    return AddSubmissionAttachmentUseCase(
        uow, submission_repo, storage, get_student_homework, open_submission
    )


AddSubmissionAttachmentUseCaseDep = Annotated[
    UseCase[[UserId, HomeworkId, AddSubmissionAttachmentCommand], SubmissionAttachment],
    Depends(get_add_submission_attachment_use_case),
]


def get_remove_submission_attachment_use_case(
    uow: UowDep,
    submission_repo: HomeworkSubmissionRepositoryDep,
    storage: FileStorageDep,
    get_student_homework: GetStudentHomeworkUseCaseDep,
) -> RemoveSubmissionAttachmentUseCase:
    return RemoveSubmissionAttachmentUseCase(uow, submission_repo, storage, get_student_homework)


RemoveSubmissionAttachmentUseCaseDep = Annotated[
    UseCase[[UserId, HomeworkId, SubmissionAttachmentId], None],
    Depends(get_remove_submission_attachment_use_case),
]


def get_homework_submission_use_case(
    submission_repo: HomeworkSubmissionRepositoryDep,
    get_student_homework: GetStudentHomeworkUseCaseDep,
) -> GetHomeworkSubmissionUseCase:
    return GetHomeworkSubmissionUseCase(submission_repo, get_student_homework)


GetHomeworkSubmissionUseCaseDep = Annotated[
    UseCase[[UserId, HomeworkId], SubmissionView | None],
    Depends(get_homework_submission_use_case),
]


def get_submission_attachment_download_url_use_case(
    submission_repo: HomeworkSubmissionRepositoryDep,
    storage: FileStorageDep,
    get_student_homework: GetStudentHomeworkUseCaseDep,
) -> GetSubmissionAttachmentDownloadUrlUseCase:
    return GetSubmissionAttachmentDownloadUrlUseCase(submission_repo, storage, get_student_homework)


GetSubmissionAttachmentDownloadUrlUseCaseDep = Annotated[
    UseCase[[UserId, HomeworkId, SubmissionAttachmentId], str],
    Depends(get_submission_attachment_download_url_use_case),
]


def get_submit_homework_use_case(
    uow: UowDep,
    submission_repo: HomeworkSubmissionRepositoryDep,
    get_student_homework: GetStudentHomeworkUseCaseDep,
    open_submission: OpenSubmissionUseCaseDep,
) -> SubmitHomeworkUseCase:
    return SubmitHomeworkUseCase(uow, submission_repo, get_student_homework, open_submission)


SubmitHomeworkUseCaseDep = Annotated[
    UseCase[[UserId, HomeworkId, SubmitHomeworkCommand], SubmissionView],
    Depends(get_submit_homework_use_case),
]


def get_reserve_submission_upload_use_case(
    uow: UowDep,
    storage: FileStorageDep,
    get_student_homework: GetStudentHomeworkUseCaseDep,
    open_submission: OpenSubmissionUseCaseDep,
) -> ReserveSubmissionUploadUseCase:
    return ReserveSubmissionUploadUseCase(uow, storage, get_student_homework, open_submission)


ReserveSubmissionUploadUseCaseDep = Annotated[
    UseCase[[UserId, HomeworkId, ReserveUploadCommand], PresignedUpload],
    Depends(get_reserve_submission_upload_use_case),
]


# --------------------------------------------------------------------------------
# Homework Review Use Cases
# --------------------------------------------------------------------------------


def get_homework_submissions_use_case(
    submission_repo: HomeworkSubmissionRepositoryDep,
    membership_repo: MembershipRepositoryDep,
    tutor_student_repo: TutorStudentRepositoryDep,
    user_repo: UserRepositoryDep,
    get_owned_homework: GetOwnedHomeworkUseCaseDep,
) -> GetHomeworkSubmissionsUseCase:
    return GetHomeworkSubmissionsUseCase(
        submission_repo, membership_repo, tutor_student_repo, user_repo, get_owned_homework
    )


GetHomeworkSubmissionsUseCaseDep = Annotated[
    UseCase[[UserId, HomeworkId], list[HomeworkSubmissionEntry]],
    Depends(get_homework_submissions_use_case),
]


def get_reviewable_submission_use_case(
    submission_repo: HomeworkSubmissionRepositoryDep,
    get_owned_homework: GetOwnedHomeworkUseCaseDep,
) -> GetReviewableSubmissionUseCase:
    return GetReviewableSubmissionUseCase(submission_repo, get_owned_homework)


GetReviewableSubmissionUseCaseDep = Annotated[
    GetReviewableSubmissionUseCase, Depends(get_reviewable_submission_use_case)
]


def get_grade_submission_use_case(
    uow: UowDep,
    submission_repo: HomeworkSubmissionRepositoryDep,
    get_reviewable_submission: GetReviewableSubmissionUseCaseDep,
) -> GradeSubmissionUseCase:
    return GradeSubmissionUseCase(uow, submission_repo, get_reviewable_submission)


GradeSubmissionUseCaseDep = Annotated[
    UseCase[[UserId, HomeworkId, HomeworkSubmissionId, GradeSubmissionCommand], SubmissionView],
    Depends(get_grade_submission_use_case),
]


def get_reviewable_attachment_download_url_use_case(
    submission_repo: HomeworkSubmissionRepositoryDep,
    storage: FileStorageDep,
    get_reviewable_submission: GetReviewableSubmissionUseCaseDep,
) -> GetReviewableAttachmentDownloadUrlUseCase:
    return GetReviewableAttachmentDownloadUrlUseCase(
        submission_repo, storage, get_reviewable_submission
    )


GetReviewableAttachmentDownloadUrlUseCaseDep = Annotated[
    UseCase[[UserId, HomeworkId, HomeworkSubmissionId, SubmissionAttachmentId], str],
    Depends(get_reviewable_attachment_download_url_use_case),
]
