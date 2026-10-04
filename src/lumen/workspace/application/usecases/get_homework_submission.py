from lumen.core.errors import ResourceNotFoundError
from lumen.core.usecase import UseCase
from lumen.shared.domain.ids import HomeworkId, UserId
from lumen.workspace.domain.entities import HomeworkSubmission
from lumen.workspace.domain.entities.homework import Homework
from lumen.workspace.domain.interfaces.repositories import HomeworkSubmissionRepository


class GetHomeworkSubmissionUseCase:
    def __init__(
        self,
        submission_repo: HomeworkSubmissionRepository,
        get_assigned_homework: UseCase[[UserId, HomeworkId], Homework],
    ) -> None:
        self.submission_repo = submission_repo
        self.get_assigned_homework = get_assigned_homework

    async def __call__(self, student_id: UserId, homework_id: HomeworkId) -> HomeworkSubmission:
        await self.get_assigned_homework(student_id, homework_id)
        submission = await self.submission_repo.get(homework_id, student_id)
        if submission is None:
            raise ResourceNotFoundError("Homework submission", homework_id)
        return submission
