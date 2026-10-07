from datetime import UTC, datetime, timedelta
from unittest.mock import AsyncMock

import pytest

from lumen.core.errors import ResourceNotFoundError
from lumen.core.storage import FileStorage, PresignedUpload
from lumen.workspace.domain.interfaces.repositories import (
    HomeworkAttachmentRepository,
    HomeworkMaterialRepository,
)


def presigned(prefix: str, filename: str, *_args) -> PresignedUpload:
    return PresignedUpload(
        key=f"{prefix}/{filename}",
        url=f"https://storage.test/{prefix}/{filename}",
        required_headers={"Content-Type": "application/pdf"},
        expires_at=datetime.now(UTC) + timedelta(minutes=15),
    )


@pytest.fixture
def storage() -> AsyncMock:
    storage = AsyncMock(spec=FileStorage)
    storage.generate_presigned_upload_url.side_effect = presigned
    storage.generate_presigned_download_url.return_value = "https://storage.test/download"
    storage.list_object_keys.return_value = []
    return storage


@pytest.fixture
def homework_attachment_repo() -> AsyncMock:
    repo = AsyncMock(spec=HomeworkAttachmentRepository)
    repo.get.return_value = None
    repo.list_by_homework.return_value = []
    return repo


@pytest.fixture
def homework_material_repo() -> AsyncMock:
    repo = AsyncMock(spec=HomeworkMaterialRepository)
    repo.exists.return_value = False
    repo.list_by_homework.return_value = []
    return repo


@pytest.fixture
def get_owned_homework(homework) -> AsyncMock:
    return AsyncMock(return_value=homework)


@pytest.fixture
def foreign_homework(get_owned_homework, homework) -> None:
    get_owned_homework.side_effect = ResourceNotFoundError("Homework", homework.id)
