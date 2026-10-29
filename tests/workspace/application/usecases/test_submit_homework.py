from datetime import UTC, datetime, timedelta
from unittest.mock import AsyncMock

import pytest

from lumen.core.errors import InvalidInputError, ResourceNotFoundError
from lumen.workspace.application.dto import SubmitHomeworkCommand
from lumen.workspace.application.usecases.submit_homework import SubmitHomeworkUseCase
from lumen.workspace.domain.entities import SubmissionAttachment
from lumen.workspace.domain.enums import AttachmentKind, SubmissionStatus


@pytest.fixture
def open_submission(submission) -> AsyncMock:
    return AsyncMock(return_value=submission)


@pytest.fixture
def use_case(uow, submission_repo, get_student_homework, open_submission):
    return SubmitHomeworkUseCase(uow, submission_repo, get_student_homework, open_submission)


@pytest.fixture
def file(submission, submission_repo) -> SubmissionAttachment:
    attachment = SubmissionAttachment(
        submission_id=submission.id,
        kind=AttachmentKind.FILE,
        name="answer.pdf",
        s3_object_key="homeworks/h/submissions/s/1.pdf",
        mime_type="application/pdf",
        file_size_bytes=2_048,
    )
    submission_repo.list_attachments.return_value = [attachment]
    return attachment


def due_in(homework, delta: timedelta) -> None:
    homework.due_date = datetime.now(UTC) + delta


async def test_submits_an_answer_on_time(
    use_case, uow, submission_repo, submission, homework, student_id
):
    due_in(homework, timedelta(days=1))

    view = await use_case(student_id, homework.id, SubmitHomeworkCommand(answer="x = 4"))

    assert view.submission.status is SubmissionStatus.SUBMITTED_ON_TIME
    assert view.submission.answer == "x = 4"
    assert view.submission.submitted_at is not None
    submission_repo.update.assert_awaited_once_with(submission)
    uow.commit.assert_awaited_once()


@pytest.mark.usefixtures("file")
async def test_records_a_late_submission_instead_of_refusing_it(use_case, homework, student_id):
    due_in(homework, -timedelta(minutes=1))

    view = await use_case(student_id, homework.id, SubmitHomeworkCommand())

    assert view.submission.status is SubmissionStatus.SUBMITTED_LATE


async def test_accepts_attachments_alone(use_case, file, homework, student_id):
    view = await use_case(student_id, homework.id, SubmitHomeworkCommand(answer="  "))

    assert view.submission.answer is None
    assert view.attachments == [file]


async def test_needs_an_answer_or_an_attachment(use_case, uow, homework, student_id):
    with pytest.raises(InvalidInputError):
        await use_case(student_id, homework.id, SubmitHomeworkCommand(answer=""))
    uow.commit.assert_not_awaited()


@pytest.mark.usefixtures("outsider")
async def test_refuses_a_homework_outside_the_students_workspaces(
    use_case, open_submission, homework, other_student_id
):
    with pytest.raises(ResourceNotFoundError):
        await use_case(other_student_id, homework.id, SubmitHomeworkCommand(answer="x"))
    open_submission.assert_not_awaited()
