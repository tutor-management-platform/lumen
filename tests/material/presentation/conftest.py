from datetime import UTC, datetime, timedelta

import pytest
from fastapi import FastAPI

from lumen.core.storage import FileStorage, ObjectInfo, PresignedUpload
from lumen.core.storage.deps import get_file_storage


class FakeFileStorage(FileStorage):
    def __init__(self) -> None:
        self.deleted: list[str] = []

    async def generate_presigned_upload_url(
        self,
        prefix: str,
        filename: str,
        content_type: str,
        size_bytes: int,
        expires_in: timedelta | None = None,
    ) -> PresignedUpload:
        key = f"{prefix.strip('/')}/{filename}"
        return PresignedUpload(
            key=key,
            url=f"https://storage.test/{key}?signature=upload",
            required_headers={"Content-Type": content_type, "Content-Length": str(size_bytes)},
            expires_at=datetime.now(UTC) + timedelta(minutes=15),
        )

    async def generate_presigned_download_url(
        self, key: str, filename: str, expires_in: timedelta | None = None
    ) -> str:
        return f"https://storage.test/{key}?signature=download"

    async def get_object_info(self, key: str) -> ObjectInfo:
        return ObjectInfo(key=key, size_bytes=24_576, content_type="application/pdf")

    async def delete_object(self, key: str) -> None:
        self.deleted.append(key)

    async def list_object_keys(self, prefix: str) -> list[str]:
        return []


@pytest.fixture
def file_storage() -> FakeFileStorage:
    return FakeFileStorage()


@pytest.fixture
def app(app: FastAPI, file_storage: FakeFileStorage) -> FastAPI:
    # ASGITransport skips the lifespan that builds app.state.storage, and these
    # endpoints only need the storage contract — not a live bucket.
    app.dependency_overrides[get_file_storage] = lambda: file_storage
    return app
