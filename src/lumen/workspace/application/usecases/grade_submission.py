from lumen.core.db.uow import UnitOfWork
from lumen.shared.domain.ids import HomeworkId, HomeworkSubmissionId, UserId
from lumen.shared.domain.mixins import utcnow
from lumen.workspace.application.dto import GradeSubmissionCommand, SubmissionView
from lumen.workspace.application.usecases.get_reviewable_submission import (
    GetReviewableSubmissionUseCase,
)
from lumen.workspace.domain.interfaces.repositories import HomeworkSubmissionRepository


class GradeSubmissionUseCase:
    def __init__(
        self,
        uow: UnitOfWork,
        submission_repo: HomeworkSubmissionRepository,
        get_reviewable_submission: GetReviewableSubmissionUseCase,
    ) -> None:
        self.uow = uow
        self.submission_repo = submission_repo
        self.get_reviewable_submission = get_reviewable_submission

    async def __call__(
        self,
        tutor_id: UserId,
        homework_id: HomeworkId,
        submission_id: HomeworkSubmissionId,
        command: GradeSubmissionCommand,
    ) -> SubmissionView:
        view = await self.get_reviewable_submission(tutor_id, homework_id, submission_id)
        view.submission.review(command.grade, command.feedback, utcnow())
        await self.submission_repo.update(view.submission)
        await self.uow.commit()
        return view
