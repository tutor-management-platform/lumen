from datetime import UTC, datetime
from unittest.mock import AsyncMock

import pytest

from lumen.core.errors import ResourceNotFoundError
from lumen.workspace.application.dto import GradeSubmissionCommand, SubmissionView
from lumen.workspace.application.usecases.grade_submission import GradeSubmissionUseCase
from lumen.workspace.domain.enums import SubmissionStatus


@pytest.fixture
def get_reviewable_submission(submission) -> AsyncMock:
    submission.submit("x = 4", None, datetime(2026, 11, 1, tzinfo=UTC))
    return AsyncMock(return_value=SubmissionView(submission=submission, attachments=[]))


@pytest.fixture
def use_case(uow, submission_repo, get_reviewable_submission) -> GradeSubmissionUseCase:
    return GradeSubmissionUseCase(uow, submission_repo, get_reviewable_submission)


async def test_records_the_grade_and_feedback(
    use_case, uow, submission_repo, submission, homework, tutor_id
):
    view = await use_case(
        tutor_id, homework.id, submission.id, GradeSubmissionCommand(grade=9, feedback="Neat")
    )

    assert view.submission.status is SubmissionStatus.REVIEWED
    assert (view.submission.grade, view.submission.feedback) == (9, "Neat")
    submission_repo.update.assert_awaited_once_with(submission)
    uow.commit.assert_awaited_once()


async def test_does_not_grade_what_the_tutor_cannot_review(
    use_case, uow, submission_repo, get_reviewable_submission, submission, homework, tutor_id
):
    get_reviewable_submission.side_effect = ResourceNotFoundError("Homework", homework.id)

    with pytest.raises(ResourceNotFoundError):
        await use_case(tutor_id, homework.id, submission.id, GradeSubmissionCommand(grade=5))

    submission_repo.update.assert_not_awaited()
    uow.commit.assert_not_awaited()


@pytest.mark.parametrize("grade", [0, 11])
def test_the_grade_stays_on_the_scale(grade):
    with pytest.raises(ValueError, match="grade"):
        GradeSubmissionCommand(grade=grade)
