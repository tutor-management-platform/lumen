import pytest

from lumen.core.errors import ResourceNotFoundError
from lumen.workspace.application.usecases.get_homework_submission import (
    GetHomeworkSubmissionUseCase,
)
from lumen.workspace.domain.entities import SubmissionAttachment
from lumen.workspace.domain.enums import AttachmentKind


@pytest.fixture
def use_case(submission_repo, get_student_homework):
    return GetHomeworkSubmissionUseCase(submission_repo, get_student_homework)


async def test_returns_the_submission_with_its_attachments(
    use_case, submission_repo, submission, homework, student_id, student_homework
):
    link = SubmissionAttachment(
        submission_id=submission.id, kind=AttachmentKind.LINK, url="https://a.io"
    )
    submission_repo.list_attachments.return_value = [link]

    view = await use_case(student_id, homework.id)

    assert (view.submission, view.attachments) == (submission, [link])
    submission_repo.get.assert_awaited_once_with(homework.id, student_homework.tutor_student_id)


async def test_returns_nothing_for_a_homework_not_started_yet(
    use_case, submission_repo, homework, student_id
):
    submission_repo.get.return_value = None

    assert await use_case(student_id, homework.id) is None


@pytest.mark.usefixtures("outsider")
async def test_hides_a_homework_outside_the_students_workspaces(
    use_case, homework, other_student_id
):
    with pytest.raises(ResourceNotFoundError):
        await use_case(other_student_id, homework.id)
