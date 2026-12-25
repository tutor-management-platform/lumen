from lumen.core.db.uow import UnitOfWork
from lumen.core.errors import InvalidInputError, ResourceNotFoundError
from lumen.core.storage import FileStorage
from lumen.identity.domain.interfaces.repositories import UserRepository
from lumen.shared.domain.ids import HomeworkId, HomeworkSubmissionId, SubmissionAttachmentId, UserId
from lumen.shared.domain.mixins import utcnow
from lumen.student.domain.ports import TutorStudentRepository
from lumen.workspace.application.homeworks import GetOwnedHomeworkUseCase
from lumen.workspace.application.submissions import (
    GradeSubmissionCommand,
    HomeworkSubmissionEntry,
    SubmissionView,
)
from lumen.workspace.domain.ports import HomeworkSubmissionRepository, WorkspaceMembershipRepository


class GetHomeworkSubmissionsUseCase:
    def __init__(
        self,
        submission_repo: HomeworkSubmissionRepository,
        membership_repo: WorkspaceMembershipRepository,
        tutor_student_repo: TutorStudentRepository,
        user_repo: UserRepository,
        get_owned_homework: GetOwnedHomeworkUseCase,
    ) -> None:
        self.submission_repo = submission_repo
        self.membership_repo = membership_repo
        self.tutor_student_repo = tutor_student_repo
        self.user_repo = user_repo
        self.get_owned_homework = get_owned_homework

    async def __call__(
        self, tutor_id: UserId, homework_id: HomeworkId
    ) -> list[HomeworkSubmissionEntry]:
        homework = await self.get_owned_homework(tutor_id, homework_id)
        memberships = await self.membership_repo.list_active(homework.workspace_id)
        submission_by_entry = {
            submission.tutor_student_id: submission
            for submission in await self.submission_repo.list_submitted(homework_id)
        }
        entry_ids = list(
            dict.fromkeys(
                [membership.tutor_student_id for membership in memberships]
                + list(submission_by_entry)
            )
        )
        if not entry_ids:
            return []

        entries = await self.tutor_student_repo.get_by_ids(entry_ids)
        students = await self.user_repo.get_by_ids([entry.student_id for entry in entries])
        student_by_id = {student.id: student for student in students}
        student_by_entry = {
            entry.id: student_by_id[entry.student_id]
            for entry in entries
            if entry.student_id in student_by_id
        }

        return [
            HomeworkSubmissionEntry(
                tutor_student_id=entry_id,
                student_id=student.id,
                full_name=student.full_name,
                email=student.email,
                submission=submission_by_entry.get(entry_id),
            )
            for entry_id in entry_ids
            if (student := student_by_entry.get(entry_id))
        ]


class GetReviewableSubmissionUseCase:
    def __init__(
        self,
        submission_repo: HomeworkSubmissionRepository,
        get_owned_homework: GetOwnedHomeworkUseCase,
    ) -> None:
        self.submission_repo = submission_repo
        self.get_owned_homework = get_owned_homework

    async def __call__(
        self, tutor_id: UserId, homework_id: HomeworkId, submission_id: HomeworkSubmissionId
    ) -> SubmissionView:
        await self.get_owned_homework(tutor_id, homework_id)
        submission = await self.submission_repo.get_submitted(homework_id, submission_id)
        if submission is None:
            raise ResourceNotFoundError("Homework submission", submission_id)
        return SubmissionView(
            submission=submission,
            attachments=await self.submission_repo.list_attachments(submission.id),
        )


class GradeSubmissionUseCase:
    def __init__(
        self,
        uow: UnitOfWork,
        submission_repo: HomeworkSubmissionRepository,
        get_reviewable_submission: GetReviewableSubmissionUseCase,
    ) -> None:
        self.uow = uow
        self.submission_repo = submission_repo
        self.get_reviewable_submission = get_reviewable_submission

    async def __call__(
        self,
        tutor_id: UserId,
        homework_id: HomeworkId,
        submission_id: HomeworkSubmissionId,
        command: GradeSubmissionCommand,
    ) -> SubmissionView:
        view = await self.get_reviewable_submission(tutor_id, homework_id, submission_id)
        view.submission.review(command.grade, command.feedback, utcnow())
        await self.submission_repo.update(view.submission)
        await self.uow.commit()
        return view


class GetReviewableAttachmentDownloadUrlUseCase:
    def __init__(
        self,
        submission_repo: HomeworkSubmissionRepository,
        storage: FileStorage,
        get_reviewable_submission: GetReviewableSubmissionUseCase,
    ) -> None:
        self.submission_repo = submission_repo
        self.storage = storage
        self.get_reviewable_submission = get_reviewable_submission

    async def __call__(
        self,
        tutor_id: UserId,
        homework_id: HomeworkId,
        submission_id: HomeworkSubmissionId,
        attachment_id: SubmissionAttachmentId,
    ) -> str:
        view = await self.get_reviewable_submission(tutor_id, homework_id, submission_id)
        attachment = await self.submission_repo.get_attachment(view.submission.id, attachment_id)
        if attachment is None:
            raise ResourceNotFoundError("Submission attachment", attachment_id)
        if attachment.s3_object_key is None:
            raise InvalidInputError("A link has nothing to download")
        return await self.storage.generate_presigned_download_url(
            attachment.s3_object_key, attachment.name or "download"
        )
