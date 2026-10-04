from unittest.mock import AsyncMock
from uuid import uuid4

import pytest

from lumen.core.errors import ResourceNotFoundError
from lumen.core.storage import FileStorage
from lumen.shared.domain.ids import SubmissionAttachmentId
from lumen.workspace.application.usecases.get_submission_attachment_download_url import (
    GetSubmissionAttachmentDownloadUrlUseCase,
)
from lumen.workspace.domain.entities import HomeworkSubmission, SubmissionAttachment


@pytest.fixture
def attachment() -> SubmissionAttachment:
    return SubmissionAttachment(
        file_name="answer.pdf",
        mime_type="application/pdf",
        file_size_bytes=2_048,
        s3_object_key="homework-submissions/h/s/answer.pdf",
    )


@pytest.fixture
def get_submission(homework, student_id, attachment) -> AsyncMock:
    return AsyncMock(
        return_value=HomeworkSubmission.submit(homework.id, student_id, None, None, [attachment])
    )


@pytest.fixture
def storage() -> AsyncMock:
    storage = AsyncMock(spec=FileStorage)
    storage.generate_presigned_download_url.return_value = "https://storage.test/answer"
    return storage


@pytest.fixture
def use_case(storage, get_submission) -> GetSubmissionAttachmentDownloadUrlUseCase:
    return GetSubmissionAttachmentDownloadUrlUseCase(storage, get_submission)


async def test_signs_the_attachment_of_the_own_submission(
    use_case, storage, get_submission, attachment, homework, student_id
):
    url = await use_case(student_id, homework.id, attachment.id)

    assert url == "https://storage.test/answer"
    get_submission.assert_awaited_once_with(student_id, homework.id)
    storage.generate_presigned_download_url.assert_awaited_once_with(
        attachment.s3_object_key, "answer.pdf"
    )


async def test_rejects_an_attachment_outside_the_submission(
    use_case, storage, homework, student_id
):
    with pytest.raises(ResourceNotFoundError):
        await use_case(student_id, homework.id, SubmissionAttachmentId(uuid4()))
    storage.generate_presigned_download_url.assert_not_awaited()
