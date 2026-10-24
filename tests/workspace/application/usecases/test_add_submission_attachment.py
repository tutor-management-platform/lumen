from unittest.mock import AsyncMock

import pytest

from lumen.core.errors import ResourceNotFoundError
from lumen.workspace.application.dto import AddSubmissionFileCommand, AddSubmissionLinkCommand
from lumen.workspace.application.usecases.add_submission_attachment import (
    AddSubmissionAttachmentUseCase,
)
from lumen.workspace.domain.enums import AttachmentKind


@pytest.fixture
def open_submission(submission) -> AsyncMock:
    return AsyncMock(return_value=submission)


@pytest.fixture
def use_case(uow, submission_repo, storage, get_student_homework, open_submission):
    return AddSubmissionAttachmentUseCase(
        uow, submission_repo, storage, get_student_homework, open_submission
    )


async def test_stores_a_file_under_the_submission_and_hands_out_its_upload(
    use_case, uow, submission_repo, storage, submission, homework, student_id
):
    added = await use_case(
        student_id,
        homework.id,
        AddSubmissionFileCommand(
            file_name="answer.pdf", mime_type="application/pdf", file_size_bytes=2_048
        ),
    )

    prefix = f"homeworks/{homework.id}/submissions/{submission.id}"
    storage.generate_presigned_upload_url.assert_awaited_once_with(
        prefix, "answer.pdf", "application/pdf", 2_048
    )
    assert added.upload is not None
    assert added.attachment.s3_object_key == added.upload.key
    assert added.attachment.kind is AttachmentKind.FILE
    submission_repo.add_attachment.assert_awaited_once_with(added.attachment)
    uow.commit.assert_awaited_once()


async def test_stores_a_link_without_an_upload(
    use_case, submission_repo, storage, homework, student_id
):
    added = await use_case(
        student_id, homework.id, AddSubmissionLinkCommand(url="https://a.io", name="Draft")
    )

    assert added.upload is None
    assert (added.attachment.url, added.attachment.name) == ("https://a.io", "Draft")
    storage.generate_presigned_upload_url.assert_not_awaited()


@pytest.mark.usefixtures("outsider")
async def test_refuses_a_homework_outside_the_students_workspaces(
    use_case, submission_repo, open_submission, homework, other_student_id
):
    with pytest.raises(ResourceNotFoundError):
        await use_case(other_student_id, homework.id, AddSubmissionLinkCommand(url="https://a.io"))
    open_submission.assert_not_awaited()
    submission_repo.add_attachment.assert_not_awaited()
