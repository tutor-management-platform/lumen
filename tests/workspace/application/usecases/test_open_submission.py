import pytest

from lumen.core.errors import InvalidStateError
from lumen.workspace.application.usecases.open_submission import OpenSubmissionUseCase
from lumen.workspace.domain.enums import SubmissionStatus


@pytest.fixture
def use_case(submission_repo) -> OpenSubmissionUseCase:
    return OpenSubmissionUseCase(submission_repo)


async def test_reuses_the_students_submission(
    use_case, submission_repo, submission, student_homework
):
    assert await use_case(student_homework) == submission
    submission_repo.create.assert_not_awaited()


async def test_creates_a_draft_on_the_first_action(use_case, submission_repo, student_homework):
    submission_repo.get.return_value = None

    opened = await use_case(student_homework)

    assert opened.status is SubmissionStatus.DRAFT
    assert opened.workspace_student_id == student_homework.membership_id
    submission_repo.create.assert_awaited_once_with(opened)


async def test_refuses_to_change_a_reviewed_submission(use_case, submission, student_homework):
    submission.status = SubmissionStatus.REVIEWED

    with pytest.raises(InvalidStateError):
        await use_case(student_homework)
