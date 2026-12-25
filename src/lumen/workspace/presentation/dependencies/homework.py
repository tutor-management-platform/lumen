from typing import Annotated
from uuid import UUID

from fastapi import Depends

from lumen.core.storage import PresignedUpload
from lumen.core.storage.deps import FileStorageDep
from lumen.core.usecase import UseCase
from lumen.identity.domain.interfaces.security import AccessClaims
from lumen.identity.presentation.api import UserRepositoryDep
from lumen.material.presentation import GetMaterialsByIdsUseCaseDep, GetMaterialUseCaseDep
from lumen.shared.domain.ids import (
    HomeworkId,
    HomeworkSubmissionId,
    MaterialId,
    SubmissionAttachmentId,
    UserId,
)
from lumen.student.presentation import (
    GetTutorStudentIdsByStudentUseCaseDep,
    TutorStudentRepositoryDep,
)
from lumen.workspace.application.attachments import (
    AttachMaterialToHomeworkUseCase,
    AttachToHomeworkCommand,
    AttachToHomeworkUseCase,
    DetachFromHomeworkUseCase,
    GetHomeworkAttachmentDownloadUrlUseCase,
    GetHomeworkAttachmentsUseCase,
    HomeworkAttachmentEntry,
    ReserveHomeworkUploadUseCase,
    ReserveUploadCommand,
)
from lumen.workspace.application.grading import (
    GetHomeworkSubmissionsUseCase,
    GetReviewableAttachmentDownloadUrlUseCase,
    GetReviewableSubmissionUseCase,
    GradeSubmissionUseCase,
)
from lumen.workspace.application.homeworks import (
    CreateHomeworkUseCase,
    DeleteHomeworkUseCase,
    GetHomeworksUseCase,
    GetOwnedHomeworkUseCase,
    GetReadableHomeworkUseCase,
    GetStudentHomeworkUseCase,
    UpdateHomeworkUseCase,
)
from lumen.workspace.application.submissions import (
    AddSubmissionAttachmentCommand,
    AddSubmissionAttachmentUseCase,
    GetHomeworkSubmissionUseCase,
    GetSubmissionAttachmentDownloadUrlUseCase,
    GradeSubmissionCommand,
    HomeworkSubmissionEntry,
    OpenSubmissionUseCase,
    RemoveSubmissionAttachmentUseCase,
    ReserveSubmissionUploadUseCase,
    SubmissionView,
    SubmitHomeworkCommand,
    SubmitHomeworkUseCase,
)
from lumen.workspace.domain.submission import SubmissionAttachment
from lumen.workspace.presentation.dependencies.adapters import (
    HomeworkAttachmentRepositoryDep,
    HomeworkMaterialRepositoryDep,
    HomeworkRepositoryDep,
    HomeworkSubmissionRepositoryDep,
    MembershipRepositoryDep,
    UowDep,
    WorkspaceRepositoryDep,
)
from lumen.workspace.presentation.dependencies.workspace import GetAccessibleWorkspaceIdsUseCaseDep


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
