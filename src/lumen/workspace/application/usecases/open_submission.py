from lumen.workspace.application.dto import StudentHomework
from lumen.workspace.domain.entities import HomeworkSubmission
from lumen.workspace.domain.interfaces.repositories import HomeworkSubmissionRepository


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
