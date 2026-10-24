import pytest

from lumen.core.errors import InvalidInputError, ResourceNotFoundError
from lumen.workspace.application.usecases.get_submission_attachment_download_url import (
    GetSubmissionAttachmentDownloadUrlUseCase,
)
from lumen.workspace.domain.entities import SubmissionAttachment
from lumen.workspace.domain.enums import AttachmentKind


@pytest.fixture
def use_case(submission_repo, storage, get_student_homework):
    return GetSubmissionAttachmentDownloadUrlUseCase(submission_repo, storage, get_student_homework)


async def test_signs_the_students_own_file(
    use_case, submission_repo, storage, submission, homework, student_id
):
    file = SubmissionAttachment(
        submission_id=submission.id,
        kind=AttachmentKind.FILE,
        name="answer.pdf",
        s3_object_key="homeworks/h/submissions/s/1.pdf",
        mime_type="application/pdf",
        file_size_bytes=2_048,
    )
    submission_repo.get_attachment.return_value = file

    assert await use_case(student_id, homework.id, file.id) == "https://storage.test/download"
    storage.generate_presigned_download_url.assert_awaited_once_with(
        file.s3_object_key, "answer.pdf"
    )


async def test_has_nothing_to_download_for_a_link(
    use_case, submission_repo, submission, homework, student_id
):
    link = SubmissionAttachment(
        submission_id=submission.id, kind=AttachmentKind.LINK, url="https://a.io"
    )
    submission_repo.get_attachment.return_value = link

    with pytest.raises(InvalidInputError):
        await use_case(student_id, homework.id, link.id)


async def test_reports_an_attachment_it_cannot_find(
    use_case, submission_repo, storage, submission, homework, student_id
):
    with pytest.raises(ResourceNotFoundError):
        await use_case(student_id, homework.id, submission.id)
    storage.generate_presigned_download_url.assert_not_awaited()
