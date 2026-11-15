from lumen.core.db.uow import UnitOfWork
from lumen.core.errors import InvalidInputError
from lumen.shared.domain.ids import HomeworkId, UserId
from lumen.shared.domain.mixins import utcnow
from lumen.workspace.application.dto import SubmissionView, SubmitHomeworkCommand
from lumen.workspace.application.usecases.get_student_homework import GetStudentHomeworkUseCase
from lumen.workspace.application.usecases.open_submission import OpenSubmissionUseCase
from lumen.workspace.domain.interfaces.repositories import HomeworkSubmissionRepository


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
