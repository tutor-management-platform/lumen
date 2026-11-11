from unittest.mock import AsyncMock

import pytest

from lumen.core.errors import InvalidStateError, ResourceNotFoundError
from lumen.workspace.application.dto import ReserveUploadCommand
from lumen.workspace.application.usecases.reserve_submission_upload import (
    ReserveSubmissionUploadUseCase,
)

COMMAND = ReserveUploadCommand(
    file_name="answer.pdf", mime_type="application/pdf", file_size_bytes=2_048
)


@pytest.fixture
def open_submission(submission) -> AsyncMock:
    return AsyncMock(return_value=submission)


@pytest.fixture
def use_case(uow, storage, get_student_homework, open_submission):
    return ReserveSubmissionUploadUseCase(uow, storage, get_student_homework, open_submission)


async def test_reserves_a_key_under_the_students_submission(
    use_case, uow, storage, submission, homework, student_id
):
    upload = await use_case(student_id, homework.id, COMMAND)

    storage.generate_presigned_upload_url.assert_awaited_once_with(
        f"homeworks/{homework.id}/submissions/{submission.id}",
        "answer.pdf",
        "application/pdf",
        2_048,
    )
    assert upload.key.startswith(f"homeworks/{homework.id}/submissions/{submission.id}/")
    uow.commit.assert_awaited_once()


async def test_reserves_nothing_for_a_submission_that_cannot_change(
    use_case, storage, open_submission, homework, student_id
):
    open_submission.side_effect = InvalidStateError("A reviewed submission can no longer change")

    with pytest.raises(InvalidStateError):
        await use_case(student_id, homework.id, COMMAND)
    storage.generate_presigned_upload_url.assert_not_awaited()


@pytest.mark.usefixtures("outsider")
async def test_refuses_a_homework_outside_the_students_workspaces(
    use_case, storage, homework, other_student_id
):
    with pytest.raises(ResourceNotFoundError):
        await use_case(other_student_id, homework.id, COMMAND)
    storage.generate_presigned_upload_url.assert_not_awaited()
