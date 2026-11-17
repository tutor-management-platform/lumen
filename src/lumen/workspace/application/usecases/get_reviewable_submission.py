from lumen.core.errors import ResourceNotFoundError
from lumen.shared.domain.ids import HomeworkId, HomeworkSubmissionId, UserId
from lumen.workspace.application.dto import SubmissionView
from lumen.workspace.application.usecases.get_owned_homework import GetOwnedHomeworkUseCase
from lumen.workspace.domain.interfaces.repositories import HomeworkSubmissionRepository


class GetReviewableSubmissionUseCase:
    def __init__(
        self,
        submission_repo: HomeworkSubmissionRepository,
        get_owned_homework: GetOwnedHomeworkUseCase,
    ) -> None:
        self.submission_repo = submission_repo
        self.get_owned_homework = get_owned_homework

    async def __call__(
        self, tutor_id: UserId, homework_id: HomeworkId, submission_id: HomeworkSubmissionId
    ) -> SubmissionView:
        await self.get_owned_homework(tutor_id, homework_id)
        submission = await self.submission_repo.get_submitted(homework_id, submission_id)
        if submission is None:
            raise ResourceNotFoundError("Homework submission", submission_id)
        return SubmissionView(
            submission=submission,
            attachments=await self.submission_repo.list_attachments(submission.id),
        )
