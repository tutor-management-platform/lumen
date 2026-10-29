from lumen.core.db.uow import UnitOfWork
from lumen.core.storage import FileStorage
from lumen.shared.domain.ids import HomeworkId, UserId
from lumen.workspace.application.dto import AddSubmissionAttachmentCommand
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
