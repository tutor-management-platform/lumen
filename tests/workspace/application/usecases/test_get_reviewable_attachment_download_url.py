from unittest.mock import AsyncMock
from uuid import uuid4

import pytest

from lumen.core.errors import InvalidInputError, ResourceNotFoundError
from lumen.shared.domain.ids import SubmissionAttachmentId
from lumen.workspace.application.dto import SubmissionView
from lumen.workspace.application.usecases.get_reviewable_attachment_download_url import (
    GetReviewableAttachmentDownloadUrlUseCase,
)
from lumen.workspace.domain.entities import SubmissionAttachment
from lumen.workspace.domain.enums import AttachmentKind


@pytest.fixture
def file(submission) -> SubmissionAttachment:
    return SubmissionAttachment(
        submission_id=submission.id,
        kind=AttachmentKind.FILE,
        name="answer.pdf",
        s3_object_key="homeworks/h/submissions/s/answer.pdf",
        mime_type="application/pdf",
        file_size_bytes=2_048,
    )


@pytest.fixture
def link(submission) -> SubmissionAttachment:
    return SubmissionAttachment(
        submission_id=submission.id, kind=AttachmentKind.LINK, url="https://a.io"
    )


@pytest.fixture
def get_reviewable_submission(submission) -> AsyncMock:
    return AsyncMock(return_value=SubmissionView(submission=submission, attachments=[]))


@pytest.fixture
def use_case(
    submission_repo, storage, get_reviewable_submission
) -> GetReviewableAttachmentDownloadUrlUseCase:
    return GetReviewableAttachmentDownloadUrlUseCase(
        submission_repo, storage, get_reviewable_submission
    )


async def test_signs_a_file_of_the_submission(
    use_case, submission_repo, storage, submission, file, homework, tutor_id
):
    submission_repo.get_attachment.return_value = file

    url = await use_case(tutor_id, homework.id, submission.id, file.id)

    assert url == "https://storage.test/download"
    storage.generate_presigned_download_url.assert_awaited_once_with(
        file.s3_object_key, "answer.pdf"
    )


async def test_a_link_has_nothing_to_sign(
    use_case, submission_repo, submission, link, homework, tutor_id
):
    submission_repo.get_attachment.return_value = link

    with pytest.raises(InvalidInputError):
        await use_case(tutor_id, homework.id, submission.id, link.id)


async def test_rejects_an_attachment_of_another_submission(
    use_case, submission_repo, storage, submission, homework, tutor_id
):
    attachment_id = SubmissionAttachmentId(uuid4())

    with pytest.raises(ResourceNotFoundError):
        await use_case(tutor_id, homework.id, submission.id, attachment_id)

    submission_repo.get_attachment.assert_awaited_once_with(submission.id, attachment_id)
    storage.generate_presigned_download_url.assert_not_awaited()
