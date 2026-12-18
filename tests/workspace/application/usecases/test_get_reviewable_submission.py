from datetime import UTC, datetime

import pytest

from lumen.core.errors import ResourceNotFoundError
from lumen.workspace.application.usecases.get_reviewable_submission import (
    GetReviewableSubmissionUseCase,
)
from lumen.workspace.domain.entities import SubmissionAttachment
from lumen.workspace.domain.enums import AttachmentKind


@pytest.fixture
def use_case(submission_repo, get_owned_homework) -> GetReviewableSubmissionUseCase:
    return GetReviewableSubmissionUseCase(submission_repo, get_owned_homework)


@pytest.fixture(autouse=True)
def submitted(submission_repo, submission):
    submission.submit("x = 4", None, datetime(2026, 11, 1, tzinfo=UTC))
    submission_repo.get_submitted.return_value = submission


async def test_returns_the_submission_with_its_attachments(
    use_case, submission_repo, submission, homework, tutor_id
):
    link = SubmissionAttachment(
        submission_id=submission.id, kind=AttachmentKind.LINK, url="https://a.io"
    )
    submission_repo.list_attachments.return_value = [link]

    view = await use_case(tutor_id, homework.id, submission.id)

    assert (view.submission, view.attachments) == (submission, [link])
    submission_repo.get_submitted.assert_awaited_once_with(homework.id, submission.id)


async def test_hides_a_submission_that_is_not_handed_in(
    use_case, submission_repo, submission, homework, tutor_id
):
    submission_repo.get_submitted.return_value = None

    with pytest.raises(ResourceNotFoundError):
        await use_case(tutor_id, homework.id, submission.id)


@pytest.mark.usefixtures("foreign_homework")
async def test_hides_a_submission_to_another_tutors_homework(
    use_case, submission_repo, submission, homework, other_tutor_id
):
    with pytest.raises(ResourceNotFoundError):
        await use_case(other_tutor_id, homework.id, submission.id)

    submission_repo.get_submitted.assert_not_awaited()
