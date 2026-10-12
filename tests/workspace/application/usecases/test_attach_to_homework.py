import pytest
from uuid6 import uuid7

from lumen.core.errors import InvalidStateError, ResourceNotFoundError
from lumen.core.storage import ObjectInfo
from lumen.workspace.application.dto import AttachFileCommand, AttachLinkCommand
from lumen.workspace.application.usecases.attach_to_homework import AttachToHomeworkUseCase
from lumen.workspace.domain.enums import AttachmentKind, AttachmentSource


@pytest.fixture
def use_case(uow, homework_attachment_repo, storage, get_owned_homework) -> AttachToHomeworkUseCase:
    return AttachToHomeworkUseCase(uow, homework_attachment_repo, storage, get_owned_homework)


@pytest.fixture
def uploaded_key(storage, homework) -> str:
    key = f"homeworks/{homework.id}/{uuid7()}.pdf"
    storage.get_object_info.return_value = ObjectInfo(
        key=key, size_bytes=2_048, content_type="application/pdf"
    )
    return key


async def test_stores_a_file_once_it_is_uploaded(
    use_case, homework_attachment_repo, uow, uploaded_key, homework, tutor_id
):
    entry = await use_case(
        tutor_id, homework.id, AttachFileCommand(key=uploaded_key, file_name="worksheet.pdf")
    )

    [stored], _ = homework_attachment_repo.create.await_args
    assert stored.s3_object_key == uploaded_key
    assert entry.id == stored.id
    assert entry.kind is AttachmentKind.FILE
    assert entry.source is AttachmentSource.UPLOAD
    assert (entry.name, entry.file_size_bytes) == ("worksheet.pdf", 2_048)
    uow.commit.assert_awaited_once()


async def test_stores_nothing_for_a_file_not_uploaded_yet(
    use_case, homework_attachment_repo, storage, uow, uploaded_key, homework, tutor_id
):
    storage.get_object_info.side_effect = ResourceNotFoundError("Stored file", uploaded_key)

    with pytest.raises(InvalidStateError):
        await use_case(
            tutor_id, homework.id, AttachFileCommand(key=uploaded_key, file_name="x.pdf")
        )
    homework_attachment_repo.create.assert_not_awaited()
    uow.commit.assert_not_awaited()


async def test_stores_a_link_right_away(use_case, homework_attachment_repo, homework, tutor_id):
    entry = await use_case(
        tutor_id, homework.id, AttachLinkCommand(url="https://example.com/read", name="Reading")
    )

    homework_attachment_repo.create.assert_awaited_once()
    assert entry.kind is AttachmentKind.LINK
    assert entry.url == "https://example.com/read"


@pytest.mark.usefixtures("foreign_homework")
async def test_refuses_a_foreign_homework(
    use_case, homework_attachment_repo, storage, uow, uploaded_key, homework, tutor_id
):
    with pytest.raises(ResourceNotFoundError):
        await use_case(
            tutor_id, homework.id, AttachFileCommand(key=uploaded_key, file_name="x.pdf")
        )
    storage.get_object_info.assert_not_awaited()
    homework_attachment_repo.create.assert_not_awaited()
    uow.commit.assert_not_awaited()
