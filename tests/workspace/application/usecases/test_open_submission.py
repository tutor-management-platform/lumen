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
    submission_repo.create_or_get.assert_not_awaited()


async def test_creates_a_draft_on_the_first_action(
    use_case, submission_repo, submission, student_homework
):
    submission_repo.get.return_value = None
    submission_repo.create_or_get.return_value = submission

    assert await use_case(student_homework) == submission

    (draft,) = submission_repo.create_or_get.await_args.args
    assert draft.status is SubmissionStatus.DRAFT
    assert draft.workspace_student_id == student_homework.membership_id


async def test_refuses_to_change_a_reviewed_submission(use_case, submission, student_homework):
    submission.status = SubmissionStatus.REVIEWED

    with pytest.raises(InvalidStateError):
        await use_case(student_homework)


async def test_refuses_an_archived_workspace_before_creating_anything(
    use_case, submission_repo, student_homework
):
    archived = student_homework.model_copy(update={"workspace_active": False})

    with pytest.raises(InvalidStateError, match="archived"):
        await use_case(archived)
    submission_repo.get.assert_not_awaited()
    submission_repo.create_or_get.assert_not_awaited()
