import logging

from pydantic import BaseModel, ConfigDict, Field

from lumen.core.db.uow import UnitOfWork
from lumen.core.errors import InvalidInputError, ResourceNotFoundError, StorageUnavailableError
from lumen.core.storage import FileStorage, PresignedUpload
from lumen.shared.domain.ids import (
    HomeworkId,
    HomeworkSubmissionId,
    SubmissionAttachmentId,
    TutorStudentId,
    UserId,
)
from lumen.shared.domain.mixins import utcnow
from lumen.shared.domain.value_objects import Email
from lumen.workspace.application.attachments import ReserveUploadCommand, uploaded_object
from lumen.workspace.application.homeworks import GetStudentHomeworkUseCase
from lumen.workspace.domain.attachment import MAX_URL_LENGTH, AttachmentKind
from lumen.workspace.domain.homework import StudentHomework
from lumen.workspace.domain.ports import HomeworkSubmissionRepository
from lumen.workspace.domain.submission import (
    MAX_GRADE,
    MIN_GRADE,
    HomeworkSubmission,
    SubmissionAttachment,
)

log = logging.getLogger(__name__)

MAX_ANSWER_LENGTH = 10000
MAX_FEEDBACK_LENGTH = 10000


def submission_prefix(homework_id: HomeworkId, submission_id: HomeworkSubmissionId) -> str:
    return f"homeworks/{homework_id}/submissions/{submission_id}"


class AddSubmissionFileCommand(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)

    kind: AttachmentKind = AttachmentKind.FILE
    key: str = Field(min_length=1, max_length=512)
    file_name: str = Field(min_length=1, max_length=255)

    async def prepare(
        self, submission: HomeworkSubmission, storage: FileStorage
    ) -> SubmissionAttachment:
        stored = await uploaded_object(
            self.key, submission_prefix(submission.homework_id, submission.id), storage
        )
        return SubmissionAttachment(
            submission_id=submission.id,
            kind=self.kind,
            name=self.file_name,
            s3_object_key=self.key,
            mime_type=stored.content_type,
            file_size_bytes=stored.size_bytes,
        )


class AddSubmissionLinkCommand(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)

    kind: AttachmentKind = AttachmentKind.LINK
    url: str = Field(min_length=1, max_length=MAX_URL_LENGTH)
    name: str | None = Field(default=None, min_length=1, max_length=255)

    async def prepare(
        self, submission: HomeworkSubmission, storage: FileStorage
    ) -> SubmissionAttachment:
        return SubmissionAttachment(
            submission_id=submission.id, kind=self.kind, url=self.url, name=self.name
        )


type AddSubmissionAttachmentCommand = AddSubmissionFileCommand | AddSubmissionLinkCommand


class SubmitHomeworkCommand(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)

    answer: str | None = Field(default=None, max_length=MAX_ANSWER_LENGTH)


class SubmissionView(BaseModel):
    submission: HomeworkSubmission
    attachments: list[SubmissionAttachment]


class GradeSubmissionCommand(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)

    grade: int = Field(ge=MIN_GRADE, le=MAX_GRADE)
    feedback: str | None = Field(default=None, max_length=MAX_FEEDBACK_LENGTH)


class HomeworkSubmissionEntry(BaseModel):
    tutor_student_id: TutorStudentId
    student_id: UserId
    full_name: str
    email: Email
    submission: HomeworkSubmission | None


class OpenSubmissionUseCase:
    def __init__(self, submission_repo: HomeworkSubmissionRepository) -> None:
        self.submission_repo = submission_repo

    async def __call__(self, student_homework: StudentHomework) -> HomeworkSubmission:
        student_homework.ensure_writable()
        submission = await self.submission_repo.get(
            student_homework.homework.id, student_homework.tutor_student_id
        )
        if submission is None:
            submission = await self.submission_repo.create_or_get(
                HomeworkSubmission(
                    homework_id=student_homework.homework.id,
                    tutor_student_id=student_homework.tutor_student_id,
                )
            )
        submission.ensure_editable()
        return submission


class AddSubmissionAttachmentUseCase:
    def __init__(
        self,
        uow: UnitOfWork,
        submission_repo: HomeworkSubmissionRepository,
        storage: FileStorage,
        get_student_homework: GetStudentHomeworkUseCase,
        open_submission: OpenSubmissionUseCase,
    ) -> None:
        self.uow = uow
        self.submission_repo = submission_repo
        self.storage = storage
        self.get_student_homework = get_student_homework
        self.open_submission = open_submission

    async def __call__(
        self, student_id: UserId, homework_id: HomeworkId, command: AddSubmissionAttachmentCommand
    ) -> SubmissionAttachment:
        submission = await self.open_submission(
            await self.get_student_homework(student_id, homework_id)
        )
        attachment = await command.prepare(submission, self.storage)

        submission.revise()
        await self.submission_repo.add_attachment(attachment)
        await self.submission_repo.update(submission)
        await self.uow.commit()
        return attachment


class RemoveSubmissionAttachmentUseCase:
    def __init__(
        self,
        uow: UnitOfWork,
        submission_repo: HomeworkSubmissionRepository,
        storage: FileStorage,
        get_student_homework: GetStudentHomeworkUseCase,
    ) -> None:
        self.uow = uow
        self.submission_repo = submission_repo
        self.storage = storage
        self.get_student_homework = get_student_homework

    async def __call__(
        self, student_id: UserId, homework_id: HomeworkId, attachment_id: SubmissionAttachmentId
    ) -> None:
        student_homework = await self.get_student_homework(student_id, homework_id)
        submission = await self.submission_repo.get(homework_id, student_homework.tutor_student_id)
        attachment = (
            await self.submission_repo.get_attachment(submission.id, attachment_id)
            if submission is not None
            else None
        )
        if submission is None or attachment is None:
            raise ResourceNotFoundError("Submission attachment", attachment_id)
        student_homework.ensure_writable()
        submission.revise()

        await self.submission_repo.delete_attachment(attachment.id)
        await self.submission_repo.update(submission)
        await self.uow.commit()
        if attachment.s3_object_key is not None:
            try:
                await self.storage.delete_object(attachment.s3_object_key)
            except StorageUnavailableError:
                log.warning(
                    "Left a removed submission file in storage: %s", attachment.s3_object_key
                )


class GetHomeworkSubmissionUseCase:
    def __init__(
        self,
        submission_repo: HomeworkSubmissionRepository,
        get_student_homework: GetStudentHomeworkUseCase,
    ) -> None:
        self.submission_repo = submission_repo
        self.get_student_homework = get_student_homework

    async def __call__(self, student_id: UserId, homework_id: HomeworkId) -> SubmissionView | None:
        student_homework = await self.get_student_homework(student_id, homework_id)
        submission = await self.submission_repo.get(homework_id, student_homework.tutor_student_id)
        if submission is None:
            return None
        return SubmissionView(
            submission=submission,
            attachments=await self.submission_repo.list_attachments(submission.id),
        )


class GetSubmissionAttachmentDownloadUrlUseCase:
    def __init__(
        self,
        submission_repo: HomeworkSubmissionRepository,
        storage: FileStorage,
        get_student_homework: GetStudentHomeworkUseCase,
    ) -> None:
        self.submission_repo = submission_repo
        self.storage = storage
        self.get_student_homework = get_student_homework

    async def __call__(
        self, student_id: UserId, homework_id: HomeworkId, attachment_id: SubmissionAttachmentId
    ) -> str:
        student_homework = await self.get_student_homework(student_id, homework_id)
        submission = await self.submission_repo.get(homework_id, student_homework.tutor_student_id)
        attachment = (
            await self.submission_repo.get_attachment(submission.id, attachment_id)
            if submission is not None
            else None
        )
        if attachment is None:
            raise ResourceNotFoundError("Submission attachment", attachment_id)
        if attachment.s3_object_key is None:
            raise InvalidInputError("A link has nothing to download")
        return await self.storage.generate_presigned_download_url(
            attachment.s3_object_key, attachment.name or "download"
        )


class SubmitHomeworkUseCase:
    def __init__(
        self,
        uow: UnitOfWork,
        submission_repo: HomeworkSubmissionRepository,
        get_student_homework: GetStudentHomeworkUseCase,
        open_submission: OpenSubmissionUseCase,
    ) -> None:
        self.uow = uow
        self.submission_repo = submission_repo
        self.get_student_homework = get_student_homework
        self.open_submission = open_submission

    async def __call__(
        self, student_id: UserId, homework_id: HomeworkId, command: SubmitHomeworkCommand
    ) -> SubmissionView:
        student_homework = await self.get_student_homework(student_id, homework_id)
        submission = await self.open_submission(student_homework)
        attachments = await self.submission_repo.list_attachments(submission.id)

        answer = command.answer or None
        if answer is None and not attachments:
            raise InvalidInputError("Add an answer or an attachment before submitting")

        submission.submit(answer, student_homework.homework.due_date, utcnow())
        await self.submission_repo.update(submission)
        await self.uow.commit()
        return SubmissionView(submission=submission, attachments=attachments)


class ReserveSubmissionUploadUseCase:
    def __init__(
        self,
        uow: UnitOfWork,
        storage: FileStorage,
        get_student_homework: GetStudentHomeworkUseCase,
        open_submission: OpenSubmissionUseCase,
    ) -> None:
        self.uow = uow
        self.storage = storage
        self.get_student_homework = get_student_homework
        self.open_submission = open_submission

    async def __call__(
        self, student_id: UserId, homework_id: HomeworkId, command: ReserveUploadCommand
    ) -> PresignedUpload:
        submission = await self.open_submission(
            await self.get_student_homework(student_id, homework_id)
        )
        await self.uow.commit()
        return await self.storage.generate_presigned_upload_url(
            submission_prefix(homework_id, submission.id),
            command.file_name,
            command.mime_type,
            command.file_size_bytes,
        )
