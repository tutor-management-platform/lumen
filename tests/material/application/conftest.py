from datetime import UTC, datetime
from unittest.mock import AsyncMock

import pytest

from lumen.core.db.uow import UnitOfWork
from lumen.core.outbox import Outbox
from lumen.core.storage import FileStorage, PresignedUpload
from lumen.material.application.categories import GetMaterialCategoryUseCase
from lumen.material.application.materials import GetMaterialUseCase
from lumen.material.domain.ports import MaterialCategoryRepository, MaterialRepository

UPLOAD = PresignedUpload(
    key="materials/ada/01920000.pdf",
    url="https://s3.lumen.io/lumen/materials/ada/01920000.pdf?signature=x",
    required_headers={"Content-Type": "application/pdf", "Content-Length": "24576"},
    expires_at=datetime(2026, 9, 1, 17, 15, tzinfo=UTC),
)


DOWNLOAD_URL = "https://s3.lumen.io/lumen/materials/ada/01920000.pdf?signature=y"


@pytest.fixture
def uow() -> AsyncMock:
    return AsyncMock(spec=UnitOfWork)


@pytest.fixture
def material_repo(material) -> AsyncMock:
    repo = AsyncMock(spec=MaterialRepository)
    repo.get_for_tutor.return_value = material
    return repo


@pytest.fixture
def category_repo(category) -> AsyncMock:
    repo = AsyncMock(spec=MaterialCategoryRepository)
    repo.exists.return_value = True
    repo.exists_with_name.return_value = False
    repo.get_for_tutor.return_value = category
    return repo


@pytest.fixture
def outbox() -> AsyncMock:
    return AsyncMock(spec=Outbox)


@pytest.fixture
def material_storage() -> AsyncMock:
    adapter = AsyncMock(spec=FileStorage)
    adapter.generate_presigned_upload_url.return_value = UPLOAD
    adapter.generate_presigned_download_url.return_value = DOWNLOAD_URL
    return adapter


@pytest.fixture
def get_material(material_repo) -> GetMaterialUseCase:
    return GetMaterialUseCase(material_repo)


@pytest.fixture
def get_category(category_repo) -> GetMaterialCategoryUseCase:
    return GetMaterialCategoryUseCase(category_repo)
