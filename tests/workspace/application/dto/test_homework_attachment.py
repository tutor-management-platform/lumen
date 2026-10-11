from datetime import UTC, datetime, timedelta
from unittest.mock import AsyncMock

import pytest
from pydantic import ValidationError

from lumen.core.storage import FileStorage, PresignedUpload
from lumen.workspace.application.dto import AttachFileCommand, AttachLinkCommand
from lumen.workspace.domain.enums import AttachmentKind


@pytest.fixture
def storage() -> AsyncMock:
    storage = AsyncMock(spec=FileStorage)
    storage.generate_presigned_upload_url.return_value = PresignedUpload(
        key="homeworks/h/1.pdf",
        url="https://storage.test/homeworks/h/1.pdf",
        required_headers={"Content-Type": "application/pdf"},
        expires_at=datetime.now(UTC) + timedelta(minutes=15),
    )
    return storage


class TestAttachFileCommand:
    async def test_reserves_an_upload_under_the_homework(self, storage, homework):
        command = AttachFileCommand(
            file_name="worksheet.pdf", mime_type="application/pdf", file_size_bytes=2_048
        )

        attachment, upload = await command.prepare(homework.id, storage)

        storage.generate_presigned_upload_url.assert_awaited_once_with(
            f"homeworks/{homework.id}", "worksheet.pdf", "application/pdf", 2_048
        )
        assert upload is not None
        assert attachment.kind is AttachmentKind.FILE
        assert attachment.homework_id == homework.id
        assert attachment.name == "worksheet.pdf"
        assert attachment.s3_object_key == upload.key


class TestAttachLinkCommand:
    async def test_needs_no_upload(self, storage, homework):
        command = AttachLinkCommand(url="https://example.com/read", name="Reading")

        attachment, upload = await command.prepare(homework.id, storage)

        assert upload is None
        storage.generate_presigned_upload_url.assert_not_awaited()
        assert attachment.kind is AttachmentKind.LINK
        assert (attachment.url, attachment.name) == ("https://example.com/read", "Reading")

    async def test_refuses_a_url_that_is_not_http(self, storage, homework):
        with pytest.raises(ValidationError):
            await AttachLinkCommand(url="ftp://example.com/a").prepare(homework.id, storage)
