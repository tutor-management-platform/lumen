from lumen.core.errors import ResourceNotFoundError
from lumen.shared.domain.ids import HomeworkId, UserId
from lumen.workspace.application.dto import SubmissionView
from lumen.workspace.application.usecases.get_student_homework import GetStudentHomeworkUseCase
from lumen.workspace.domain.interfaces.repositories import HomeworkSubmissionRepository


class GetHomeworkSubmissionUseCase:
    def __init__(
        self,
        submission_repo: HomeworkSubmissionRepository,
        get_student_homework: GetStudentHomeworkUseCase,
    ) -> None:
        self.submission_repo = submission_repo
        self.get_student_homework = get_student_homework

    async def __call__(self, student_id: UserId, homework_id: HomeworkId) -> SubmissionView:
        student_homework = await self.get_student_homework(student_id, homework_id)
        submission = await self.submission_repo.get(homework_id, student_homework.membership_id)
        if submission is None:
            raise ResourceNotFoundError("Homework submission", homework_id)
        return SubmissionView(
            submission=submission,
            attachments=await self.submission_repo.list_attachments(submission.id),
        )
