from datetime import UTC, datetime

import pytest

from lumen.core.errors import InvalidStateError, ResourceNotFoundError, StorageUnavailableError
from lumen.workspace.application.usecases.remove_submission_attachment import (
    RemoveSubmissionAttachmentUseCase,
)
from lumen.workspace.domain.entities import SubmissionAttachment
from lumen.workspace.domain.enums import AttachmentKind, SubmissionStatus


@pytest.fixture
def use_case(uow, submission_repo, storage, get_student_homework):
    return RemoveSubmissionAttachmentUseCase(uow, submission_repo, storage, get_student_homework)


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
    submission_repo.get_attachment.return_value = attachment
    return attachment


async def test_removes_the_row_and_then_the_object(
    use_case, uow, submission_repo, storage, submission, file, homework, student_id
):
    await use_case(student_id, homework.id, file.id)

    submission_repo.delete_attachment.assert_awaited_once_with(file.id)
    submission_repo.update.assert_awaited_once_with(submission)
    uow.commit.assert_awaited_once()
    storage.delete_object.assert_awaited_once_with(file.s3_object_key)


async def test_keeps_the_removal_when_storage_is_down(
    use_case, uow, storage, file, homework, student_id
):
    storage.delete_object.side_effect = StorageUnavailableError("down")

    await use_case(student_id, homework.id, file.id)

    uow.commit.assert_awaited_once()


async def test_removes_a_link_without_touching_storage(
    use_case, submission_repo, storage, submission, homework, student_id
):
    link = SubmissionAttachment(
        submission_id=submission.id, kind=AttachmentKind.LINK, url="https://a.io"
    )
    submission_repo.get_attachment.return_value = link

    await use_case(student_id, homework.id, link.id)

    storage.delete_object.assert_not_awaited()


async def test_reports_an_attachment_of_another_submission(
    use_case, submission_repo, file, homework, student_id
):
    submission_repo.get_attachment.return_value = None

    with pytest.raises(ResourceNotFoundError):
        await use_case(student_id, homework.id, file.id)
    submission_repo.delete_attachment.assert_not_awaited()


async def test_reports_a_student_without_a_submission(
    use_case, submission_repo, file, homework, student_id
):
    submission_repo.get.return_value = None

    with pytest.raises(ResourceNotFoundError):
        await use_case(student_id, homework.id, file.id)


async def test_refuses_to_change_a_reviewed_submission(
    use_case, uow, submission_repo, storage, submission, file, homework, student_id
):
    submission.status = SubmissionStatus.REVIEWED

    with pytest.raises(InvalidStateError):
        await use_case(student_id, homework.id, file.id)

    storage.delete_object.assert_not_awaited()
    submission_repo.delete_attachment.assert_not_awaited()
    uow.commit.assert_not_awaited()


async def test_a_removal_after_submitting_reopens_the_submission(
    use_case, submission, file, homework, student_id
):
    submission.submit("x = 4", None, datetime.now(UTC))

    await use_case(student_id, homework.id, file.id)

    assert submission.status is SubmissionStatus.DRAFT


async def test_refuses_an_archived_workspace(
    use_case,
    submission_repo,
    storage,
    get_student_homework,
    student_homework,
    file,
    homework,
    student_id,
):
    get_student_homework.return_value = student_homework.model_copy(
        update={"workspace_active": False}
    )

    with pytest.raises(InvalidStateError, match="archived"):
        await use_case(student_id, homework.id, file.id)
    submission_repo.delete_attachment.assert_not_awaited()
    storage.delete_object.assert_not_awaited()
