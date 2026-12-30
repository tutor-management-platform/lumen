from typing import Annotated

from fastapi import Depends

from lumen.core.deps import UowDep
from lumen.core.outbox.deps import OutboxDep
from lumen.core.storage.deps import FileStorageDep
from lumen.identity.presentation import UserRepositoryDep
from lumen.material.presentation import GetMaterialsByIdsUseCaseDep, GetMaterialUseCaseDep
from lumen.student.presentation import (
    GetTutorStudentIdsByStudentUseCaseDep,
    TutorStudentRepositoryDep,
)
from lumen.workspace.application.attachments import (
    AttachMaterialToHomeworkUseCase,
    AttachToHomeworkUseCase,
    DetachFromHomeworkUseCase,
    GetHomeworkAttachmentDownloadUrlUseCase,
    GetHomeworkAttachmentsUseCase,
    ReserveHomeworkUploadUseCase,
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
    GetReadableHomeworkUseCase,
    GetStudentHomeworkUseCase,
    UpdateHomeworkUseCase,
)
from lumen.workspace.application.submissions import (
    AddSubmissionAttachmentUseCase,
    GetHomeworkSubmissionUseCase,
    GetSubmissionAttachmentDownloadUrlUseCase,
    OpenSubmissionUseCase,
    RemoveSubmissionAttachmentUseCase,
    ReserveSubmissionUploadUseCase,
    SubmitHomeworkUseCase,
)
from lumen.workspace.presentation.dependencies.adapters import (
    HomeworkAttachmentRepositoryDep,
    HomeworkMaterialRepositoryDep,
    HomeworkRepositoryDep,
    HomeworkSubmissionRepositoryDep,
    MembershipRepositoryDep,
    WorkspaceRepositoryDep,
)


def get_create_homework_use_case(
    homework_repo: HomeworkRepositoryDep,
    workspace_repo: WorkspaceRepositoryDep,
    uow: UowDep,
) -> CreateHomeworkUseCase:
    return CreateHomeworkUseCase(homework_repo, workspace_repo, uow)


CreateHomeworkUseCaseDep = Annotated[CreateHomeworkUseCase, Depends(get_create_homework_use_case)]


def get_update_homework_use_case(
    homework_repo: HomeworkRepositoryDep, uow: UowDep
) -> UpdateHomeworkUseCase:
    return UpdateHomeworkUseCase(homework_repo, uow)


UpdateHomeworkUseCaseDep = Annotated[UpdateHomeworkUseCase, Depends(get_update_homework_use_case)]


def get_delete_homework_use_case(
    homework_repo: HomeworkRepositoryDep, uow: UowDep, outbox: OutboxDep
) -> DeleteHomeworkUseCase:
    return DeleteHomeworkUseCase(homework_repo, uow, outbox)


DeleteHomeworkUseCaseDep = Annotated[DeleteHomeworkUseCase, Depends(get_delete_homework_use_case)]


def get_homeworks_use_case(
    homework_repo: HomeworkRepositoryDep,
    workspace_repo: WorkspaceRepositoryDep,
    get_tutor_student_ids: GetTutorStudentIdsByStudentUseCaseDep,
) -> GetHomeworksUseCase:
    return GetHomeworksUseCase(homework_repo, workspace_repo, get_tutor_student_ids)


GetHomeworksUseCaseDep = Annotated[GetHomeworksUseCase, Depends(get_homeworks_use_case)]


def get_student_homework_use_case(
    homework_repo: HomeworkRepositoryDep,
    get_tutor_student_ids: GetTutorStudentIdsByStudentUseCaseDep,
) -> GetStudentHomeworkUseCase:
    return GetStudentHomeworkUseCase(homework_repo, get_tutor_student_ids)


GetStudentHomeworkUseCaseDep = Annotated[
    GetStudentHomeworkUseCase, Depends(get_student_homework_use_case)
]


def get_readable_homework_use_case(
    homework_repo: HomeworkRepositoryDep,
    get_student_homework: GetStudentHomeworkUseCaseDep,
) -> GetReadableHomeworkUseCase:
    return GetReadableHomeworkUseCase(homework_repo, get_student_homework)


GetReadableHomeworkUseCaseDep = Annotated[
    GetReadableHomeworkUseCase, Depends(get_readable_homework_use_case)
]


def get_attach_to_homework_use_case(
    uow: UowDep,
    attachment_repo: HomeworkAttachmentRepositoryDep,
    storage: FileStorageDep,
    homework_repo: HomeworkRepositoryDep,
) -> AttachToHomeworkUseCase:
    return AttachToHomeworkUseCase(uow, attachment_repo, storage, homework_repo)


AttachToHomeworkUseCaseDep = Annotated[
    AttachToHomeworkUseCase, Depends(get_attach_to_homework_use_case)
]


def get_reserve_homework_upload_use_case(
    storage: FileStorageDep, homework_repo: HomeworkRepositoryDep
) -> ReserveHomeworkUploadUseCase:
    return ReserveHomeworkUploadUseCase(storage, homework_repo)


ReserveHomeworkUploadUseCaseDep = Annotated[
    ReserveHomeworkUploadUseCase, Depends(get_reserve_homework_upload_use_case)
]


def get_attach_material_to_homework_use_case(
    uow: UowDep,
    homework_material_repo: HomeworkMaterialRepositoryDep,
    homework_repo: HomeworkRepositoryDep,
    get_material: GetMaterialUseCaseDep,
) -> AttachMaterialToHomeworkUseCase:
    return AttachMaterialToHomeworkUseCase(uow, homework_material_repo, homework_repo, get_material)


AttachMaterialToHomeworkUseCaseDep = Annotated[
    AttachMaterialToHomeworkUseCase, Depends(get_attach_material_to_homework_use_case)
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
    GetHomeworkAttachmentsUseCase, Depends(get_homework_attachments_use_case)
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
    GetHomeworkAttachmentDownloadUrlUseCase, Depends(get_homework_attachment_download_url_use_case)
]


def get_detach_from_homework_use_case(
    uow: UowDep,
    attachment_repo: HomeworkAttachmentRepositoryDep,
    homework_material_repo: HomeworkMaterialRepositoryDep,
    outbox: OutboxDep,
    homework_repo: HomeworkRepositoryDep,
) -> DetachFromHomeworkUseCase:
    return DetachFromHomeworkUseCase(
        uow, attachment_repo, homework_material_repo, outbox, homework_repo
    )


DetachFromHomeworkUseCaseDep = Annotated[
    DetachFromHomeworkUseCase, Depends(get_detach_from_homework_use_case)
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
    AddSubmissionAttachmentUseCase, Depends(get_add_submission_attachment_use_case)
]


def get_remove_submission_attachment_use_case(
    uow: UowDep,
    submission_repo: HomeworkSubmissionRepositoryDep,
    outbox: OutboxDep,
    get_student_homework: GetStudentHomeworkUseCaseDep,
) -> RemoveSubmissionAttachmentUseCase:
    return RemoveSubmissionAttachmentUseCase(uow, submission_repo, outbox, get_student_homework)


RemoveSubmissionAttachmentUseCaseDep = Annotated[
    RemoveSubmissionAttachmentUseCase, Depends(get_remove_submission_attachment_use_case)
]


def get_homework_submission_use_case(
    submission_repo: HomeworkSubmissionRepositoryDep,
    get_student_homework: GetStudentHomeworkUseCaseDep,
) -> GetHomeworkSubmissionUseCase:
    return GetHomeworkSubmissionUseCase(submission_repo, get_student_homework)


GetHomeworkSubmissionUseCaseDep = Annotated[
    GetHomeworkSubmissionUseCase, Depends(get_homework_submission_use_case)
]


def get_submission_attachment_download_url_use_case(
    submission_repo: HomeworkSubmissionRepositoryDep,
    storage: FileStorageDep,
    get_student_homework: GetStudentHomeworkUseCaseDep,
) -> GetSubmissionAttachmentDownloadUrlUseCase:
    return GetSubmissionAttachmentDownloadUrlUseCase(submission_repo, storage, get_student_homework)


GetSubmissionAttachmentDownloadUrlUseCaseDep = Annotated[
    GetSubmissionAttachmentDownloadUrlUseCase,
    Depends(get_submission_attachment_download_url_use_case),
]


def get_submit_homework_use_case(
    uow: UowDep,
    submission_repo: HomeworkSubmissionRepositoryDep,
    get_student_homework: GetStudentHomeworkUseCaseDep,
    open_submission: OpenSubmissionUseCaseDep,
) -> SubmitHomeworkUseCase:
    return SubmitHomeworkUseCase(uow, submission_repo, get_student_homework, open_submission)


SubmitHomeworkUseCaseDep = Annotated[SubmitHomeworkUseCase, Depends(get_submit_homework_use_case)]


def get_reserve_submission_upload_use_case(
    uow: UowDep,
    storage: FileStorageDep,
    get_student_homework: GetStudentHomeworkUseCaseDep,
    open_submission: OpenSubmissionUseCaseDep,
) -> ReserveSubmissionUploadUseCase:
    return ReserveSubmissionUploadUseCase(uow, storage, get_student_homework, open_submission)


ReserveSubmissionUploadUseCaseDep = Annotated[
    ReserveSubmissionUploadUseCase, Depends(get_reserve_submission_upload_use_case)
]


def get_homework_submissions_use_case(
    submission_repo: HomeworkSubmissionRepositoryDep,
    membership_repo: MembershipRepositoryDep,
    tutor_student_repo: TutorStudentRepositoryDep,
    user_repo: UserRepositoryDep,
    homework_repo: HomeworkRepositoryDep,
) -> GetHomeworkSubmissionsUseCase:
    return GetHomeworkSubmissionsUseCase(
        submission_repo, membership_repo, tutor_student_repo, user_repo, homework_repo
    )


GetHomeworkSubmissionsUseCaseDep = Annotated[
    GetHomeworkSubmissionsUseCase, Depends(get_homework_submissions_use_case)
]


def get_reviewable_submission_use_case(
    submission_repo: HomeworkSubmissionRepositoryDep,
    homework_repo: HomeworkRepositoryDep,
) -> GetReviewableSubmissionUseCase:
    return GetReviewableSubmissionUseCase(submission_repo, homework_repo)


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
    GradeSubmissionUseCase, Depends(get_grade_submission_use_case)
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
    GetReviewableAttachmentDownloadUrlUseCase,
    Depends(get_reviewable_attachment_download_url_use_case),
]
