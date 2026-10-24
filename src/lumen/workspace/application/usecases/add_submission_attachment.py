from lumen.core.db.uow import UnitOfWork
from lumen.core.storage import FileStorage
from lumen.shared.domain.ids import HomeworkId, UserId
from lumen.workspace.application.dto import (
    AddedSubmissionAttachment,
    AddSubmissionAttachmentCommand,
    AddSubmissionFileCommand,
    submission_prefix,
)
from lumen.workspace.application.usecases.get_student_homework import GetStudentHomeworkUseCase
from lumen.workspace.application.usecases.open_submission import OpenSubmissionUseCase
from lumen.workspace.domain.entities import SubmissionAttachment
from lumen.workspace.domain.interfaces.repositories import HomeworkSubmissionRepository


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
    ) -> AddedSubmissionAttachment:
        submission = await self.open_submission(
            await self.get_student_homework(student_id, homework_id)
        )

        if isinstance(command, AddSubmissionFileCommand):
            upload = await self.storage.generate_presigned_upload_url(
                submission_prefix(homework_id, submission.id),
                command.file_name,
                command.mime_type,
                command.file_size_bytes,
            )
            added = AddedSubmissionAttachment(
                attachment=SubmissionAttachment(
                    submission_id=submission.id,
                    kind=command.kind,
                    name=command.file_name,
                    s3_object_key=upload.key,
                    mime_type=command.mime_type,
                    file_size_bytes=command.file_size_bytes,
                ),
                upload=upload,
            )
        else:
            added = AddedSubmissionAttachment(
                attachment=SubmissionAttachment(
                    submission_id=submission.id,
                    kind=command.kind,
                    url=command.url,
                    name=command.name,
                )
            )

        await self.submission_repo.add_attachment(added.attachment)
        await self.uow.commit()
        return added
