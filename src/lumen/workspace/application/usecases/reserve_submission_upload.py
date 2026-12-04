from lumen.core.db.uow import UnitOfWork
from lumen.core.storage import FileStorage, PresignedUpload
from lumen.shared.domain.ids import HomeworkId, UserId
from lumen.workspace.application.dto import ReserveUploadCommand, submission_prefix
from lumen.workspace.application.usecases.get_student_homework import GetStudentHomeworkUseCase
from lumen.workspace.application.usecases.open_submission import OpenSubmissionUseCase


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
