from lumen.core.errors import InvalidStateError
from lumen.workspace.application.dto import StudentHomework
from lumen.workspace.domain.entities import HomeworkSubmission
from lumen.workspace.domain.interfaces.repositories import HomeworkSubmissionRepository


class OpenSubmissionUseCase:
    def __init__(self, submission_repo: HomeworkSubmissionRepository) -> None:
        self.submission_repo = submission_repo

    async def __call__(self, student_homework: StudentHomework) -> HomeworkSubmission:
        submission = await self.submission_repo.get(
            student_homework.homework.id, student_homework.membership_id
        )
        if submission is None:
            submission = HomeworkSubmission(
                homework_id=student_homework.homework.id,
                workspace_student_id=student_homework.membership_id,
            )
            await self.submission_repo.create(submission)
        if submission.is_reviewed:
            raise InvalidStateError("A reviewed submission can no longer change")
        return submission
