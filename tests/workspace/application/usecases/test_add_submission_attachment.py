from datetime import UTC, datetime
from unittest.mock import AsyncMock

import pytest
from uuid6 import uuid7

from lumen.core.errors import InvalidInputError, InvalidStateError, ResourceNotFoundError
from lumen.core.storage import ObjectInfo
from lumen.workspace.application.dto import AddSubmissionFileCommand, AddSubmissionLinkCommand
from lumen.workspace.application.usecases.add_submission_attachment import (
    AddSubmissionAttachmentUseCase,
)
from lumen.workspace.domain.enums import AttachmentKind, SubmissionStatus


@pytest.fixture
def open_submission(submission) -> AsyncMock:
    return AsyncMock(return_value=submission)


@pytest.fixture
def use_case(uow, submission_repo, storage, get_student_homework, open_submission):
    return AddSubmissionAttachmentUseCase(
        uow, submission_repo, storage, get_student_homework, open_submission
    )


@pytest.fixture
def key(submission, homework) -> str:
    return f"homeworks/{homework.id}/submissions/{submission.id}/{uuid7()}.pdf"


@pytest.fixture
def uploaded(storage, key) -> None:
    storage.get_object_info.return_value = ObjectInfo(
        key=key, size_bytes=2_048, content_type="application/pdf"
    )


@pytest.mark.usefixtures("uploaded")
async def test_attaches_an_uploaded_file_with_its_stored_size_and_type(
    use_case, uow, submission_repo, storage, key, submission, homework, student_id
):
    attachment = await use_case(
        student_id, homework.id, AddSubmissionFileCommand(key=key, file_name="answer.pdf")
    )

    storage.get_object_info.assert_awaited_once_with(key)
    assert attachment.kind is AttachmentKind.FILE
    assert (attachment.s3_object_key, attachment.name) == (key, "answer.pdf")
    assert (attachment.mime_type, attachment.file_size_bytes) == ("application/pdf", 2_048)
    assert attachment.submission_id == submission.id
    submission_repo.add_attachment.assert_awaited_once_with(attachment)
    uow.commit.assert_awaited_once()


async def test_refuses_a_file_that_is_not_uploaded_yet(
    use_case, uow, submission_repo, storage, key, homework, student_id
):
    storage.get_object_info.side_effect = ResourceNotFoundError("Stored file", key)

    with pytest.raises(InvalidStateError):
        await use_case(
            student_id, homework.id, AddSubmissionFileCommand(key=key, file_name="answer.pdf")
        )
    submission_repo.add_attachment.assert_not_awaited()
    uow.commit.assert_not_awaited()


async def test_refuses_a_key_reserved_for_another_submission(
    use_case, submission_repo, storage, homework, student_id
):
    foreign = f"homeworks/{homework.id}/submissions/{uuid7()}/{uuid7()}.pdf"

    with pytest.raises(InvalidInputError):
        await use_case(
            student_id, homework.id, AddSubmissionFileCommand(key=foreign, file_name="a.pdf")
        )
    storage.get_object_info.assert_not_awaited()
    submission_repo.add_attachment.assert_not_awaited()


async def test_attaches_a_link_without_touching_storage(
    use_case, submission_repo, storage, homework, student_id
):
    attachment = await use_case(
        student_id, homework.id, AddSubmissionLinkCommand(url="https://a.io", name="Draft")
    )

    assert (attachment.url, attachment.name) == ("https://a.io", "Draft")
    storage.get_object_info.assert_not_awaited()


async def test_a_change_after_submitting_reopens_the_submission(
    use_case, submission_repo, submission, homework, student_id
):
    submission.submit("x = 4", None, datetime.now(UTC))

    await use_case(student_id, homework.id, AddSubmissionLinkCommand(url="https://a.io"))

    assert submission.status is SubmissionStatus.DRAFT
    assert submission.submitted_at is None
    submission_repo.update.assert_awaited_once_with(submission)


@pytest.mark.usefixtures("outsider")
async def test_refuses_a_homework_outside_the_students_workspaces(
    use_case, submission_repo, open_submission, homework, other_student_id
):
    with pytest.raises(ResourceNotFoundError):
        await use_case(other_student_id, homework.id, AddSubmissionLinkCommand(url="https://a.io"))
    open_submission.assert_not_awaited()
    submission_repo.add_attachment.assert_not_awaited()
