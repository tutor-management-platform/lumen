from unittest.mock import AsyncMock
from uuid import uuid4

import pytest
from pydantic import ValidationError
from uuid6 import uuid7

from lumen.core.errors import InvalidInputError, InvalidStateError, ResourceNotFoundError
from lumen.core.storage import FileStorage, ObjectInfo
from lumen.workspace.application.dto import AttachFileCommand, AttachLinkCommand
from lumen.workspace.domain.enums import AttachmentKind


@pytest.fixture
def storage() -> AsyncMock:
    return AsyncMock(spec=FileStorage)


def own_key(homework, extension: str = ".pdf") -> str:
    return f"homeworks/{homework.id}/{uuid7()}{extension}"


class TestAttachFileCommand:
    async def test_takes_size_and_type_from_the_stored_object(self, storage, homework):
        key = own_key(homework)
        storage.get_object_info.return_value = ObjectInfo(
            key=key, size_bytes=2_048, content_type="application/pdf"
        )

        attachment = await AttachFileCommand(key=key, file_name="worksheet.pdf").prepare(
            homework.id, storage
        )

        storage.get_object_info.assert_awaited_once_with(key)
        assert attachment.kind is AttachmentKind.FILE
        assert attachment.homework_id == homework.id
        assert attachment.name == "worksheet.pdf"
        assert attachment.s3_object_key == key
        assert (attachment.mime_type, attachment.file_size_bytes) == ("application/pdf", 2_048)

    async def test_accepts_a_key_without_an_extension(self, storage, homework):
        key = own_key(homework, extension="")
        storage.get_object_info.return_value = ObjectInfo(
            key=key, size_bytes=1, content_type="application/octet-stream"
        )

        attachment = await AttachFileCommand(key=key, file_name="notes").prepare(
            homework.id, storage
        )

        assert attachment.s3_object_key == key

    @pytest.mark.parametrize(
        "key",
        [
            f"{uuid7()}.pdf",
            f"homeworks/{uuid4()}/{uuid7()}.pdf",
            "materials/tutor/{uuid}.pdf",
            "homeworks/{homework}/submissions/{uuid}/{uuid}.pdf",
            "homeworks/{homework}/../{uuid}.pdf",
            "homeworks/{homework}/notes.pdf",
        ],
    )
    async def test_refuses_a_key_not_reserved_for_this_homework(self, storage, homework, key):
        key = key.format(homework=homework.id, uuid=uuid7())

        with pytest.raises(InvalidInputError):
            await AttachFileCommand(key=key, file_name="x.pdf").prepare(homework.id, storage)
        storage.get_object_info.assert_not_awaited()

    async def test_waits_for_the_upload_to_finish(self, storage, homework):
        key = own_key(homework)
        storage.get_object_info.side_effect = ResourceNotFoundError("Stored file", key)

        with pytest.raises(InvalidStateError):
            await AttachFileCommand(key=key, file_name="x.pdf").prepare(homework.id, storage)

    async def test_refuses_an_empty_upload(self, storage, homework):
        key = own_key(homework)
        storage.get_object_info.return_value = ObjectInfo(
            key=key, size_bytes=0, content_type="application/pdf"
        )

        with pytest.raises(InvalidInputError):
            await AttachFileCommand(key=key, file_name="x.pdf").prepare(homework.id, storage)


class TestAttachLinkCommand:
    async def test_needs_nothing_from_storage(self, storage, homework):
        command = AttachLinkCommand(url="https://example.com/read", name="Reading")

        attachment = await command.prepare(homework.id, storage)

        storage.get_object_info.assert_not_awaited()
        assert attachment.kind is AttachmentKind.LINK
        assert (attachment.url, attachment.name) == ("https://example.com/read", "Reading")

    async def test_refuses_a_url_that_is_not_http(self, storage, homework):
        with pytest.raises(ValidationError):
            await AttachLinkCommand(url="ftp://example.com/a").prepare(homework.id, storage)
