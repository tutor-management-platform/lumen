import pytest
from pydantic import ValidationError

from lumen.core.errors import ResourceNotFoundError
from lumen.workspace.application.dto import AttachFileCommand, AttachLinkCommand
from lumen.workspace.application.usecases.attach_to_homework import AttachToHomeworkUseCase
from lumen.workspace.domain.enums import AttachmentKind, AttachmentSource

FILE = AttachFileCommand(
    file_name="worksheet.pdf", mime_type="application/pdf", file_size_bytes=2_048
)


@pytest.fixture
def use_case(uow, homework_attachment_repo, storage, get_owned_homework) -> AttachToHomeworkUseCase:
    return AttachToHomeworkUseCase(uow, homework_attachment_repo, storage, get_owned_homework)


async def test_attaches_a_file_and_hands_out_its_upload(
    use_case, homework_attachment_repo, storage, uow, homework, tutor_id
):
    created = await use_case(tutor_id, homework.id, FILE)

    storage.generate_presigned_upload_url.assert_awaited_once_with(
        f"homeworks/{homework.id}", "worksheet.pdf", "application/pdf", 2_048
    )
    [stored], _ = homework_attachment_repo.create.await_args
    assert stored.kind is AttachmentKind.FILE
    assert stored.s3_object_key == f"homeworks/{homework.id}/worksheet.pdf"
    assert created.upload is not None
    assert created.upload.key == stored.s3_object_key
    assert created.attachment.source is AttachmentSource.UPLOAD
    assert created.attachment.name == "worksheet.pdf"
    uow.commit.assert_awaited_once()


async def test_attaches_a_link_without_an_upload(
    use_case, homework_attachment_repo, storage, homework, tutor_id
):
    created = await use_case(
        tutor_id, homework.id, AttachLinkCommand(url="https://example.com/read", name="Reading")
    )

    storage.generate_presigned_upload_url.assert_not_awaited()
    assert created.upload is None
    assert created.attachment.kind is AttachmentKind.LINK
    assert created.attachment.url == "https://example.com/read"
    assert created.attachment.name == "Reading"
    homework_attachment_repo.create.assert_awaited_once()


async def test_rejects_a_link_that_is_not_http(
    use_case, homework_attachment_repo, homework, tutor_id
):
    with pytest.raises(ValidationError):
        await use_case(tutor_id, homework.id, AttachLinkCommand(url="ftp://example.com/a"))
    homework_attachment_repo.create.assert_not_awaited()


@pytest.mark.usefixtures("foreign_homework")
async def test_refuses_a_foreign_homework(
    use_case, homework_attachment_repo, storage, uow, homework, tutor_id
):
    with pytest.raises(ResourceNotFoundError):
        await use_case(tutor_id, homework.id, FILE)
    storage.generate_presigned_upload_url.assert_not_awaited()
    homework_attachment_repo.create.assert_not_awaited()
    uow.commit.assert_not_awaited()
