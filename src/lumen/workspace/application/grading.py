from dataclasses import dataclass

from lumen.core.db.uow import UnitOfWork
from lumen.core.storage import FileStorage
from lumen.identity.domain.ports import UserRepository
from lumen.shared.domain.ids import HomeworkId, HomeworkSubmissionId, SubmissionAttachmentId, UserId
from lumen.shared.domain.mixins import utcnow
from lumen.shared.errors import InvalidInputError, ResourceNotFoundError
from lumen.student.domain.ports import TutorStudentRepository
from lumen.workspace.application.submissions import (
    GradeSubmissionCommand,
    HomeworkSubmissionEntry,
    SubmissionView,
)
from lumen.workspace.domain.ports import (
    HomeworkRepository,
    HomeworkSubmissionRepository,
    WorkspaceMembershipRepository,
)


@dataclass(frozen=True, slots=True)
class GetHomeworkSubmissionsUseCase:
    submission_repo: HomeworkSubmissionRepository
    membership_repo: WorkspaceMembershipRepository
    tutor_student_repo: TutorStudentRepository
    user_repo: UserRepository
    homework_repo: HomeworkRepository

    async def __call__(
        self, tutor_id: UserId, homework_id: HomeworkId
    ) -> list[HomeworkSubmissionEntry]:
        homework = await self.homework_repo.get_for_tutor(tutor_id, homework_id)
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


@dataclass(frozen=True, slots=True)
class GetReviewableSubmissionUseCase:
    submission_repo: HomeworkSubmissionRepository
    homework_repo: HomeworkRepository

    async def __call__(
        self,
        tutor_id: UserId,
        homework_id: HomeworkId,
        submission_id: HomeworkSubmissionId,
        *,
        for_update: bool = False,
    ) -> SubmissionView:
        await self.homework_repo.get_for_tutor(tutor_id, homework_id)
        submission = await self.submission_repo.get_submitted(
            homework_id, submission_id, for_update=for_update
        )
        if submission is None:
            raise ResourceNotFoundError("Homework submission", submission_id)
        return SubmissionView(
            submission=submission,
            attachments=await self.submission_repo.list_attachments(submission.id),
        )


@dataclass(frozen=True, slots=True)
class GradeSubmissionUseCase:
    uow: UnitOfWork
    submission_repo: HomeworkSubmissionRepository
    get_reviewable_submission: GetReviewableSubmissionUseCase

    async def __call__(
        self,
        tutor_id: UserId,
        homework_id: HomeworkId,
        submission_id: HomeworkSubmissionId,
        command: GradeSubmissionCommand,
    ) -> SubmissionView:
        view = await self.get_reviewable_submission(
            tutor_id, homework_id, submission_id, for_update=True
        )
        view.submission.review(command.grade, command.feedback, utcnow())
        await self.submission_repo.update(view.submission)
        await self.uow.commit()
        return view


@dataclass(frozen=True, slots=True)
class GetReviewableAttachmentDownloadUrlUseCase:
    submission_repo: HomeworkSubmissionRepository
    storage: FileStorage
    get_reviewable_submission: GetReviewableSubmissionUseCase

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
