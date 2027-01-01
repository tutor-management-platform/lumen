from abc import abstractmethod
from datetime import timedelta
from typing import Protocol

from lumen.core.storage.objects import ObjectInfo, PresignedUpload


class FileStorage(Protocol):
    @abstractmethod
    async def generate_presigned_upload_url(
        self,
        prefix: str,
        filename: str,
        content_type: str,
        size_bytes: int,
        expires_in: timedelta | None = None,
    ) -> PresignedUpload: ...

    @abstractmethod
    async def generate_presigned_download_url(
        self,
        key: str,
        filename: str,
        expires_in: timedelta | None = None,
        *,
        inline: bool = False,
        check_exists: bool = True,
    ) -> str: ...

    @abstractmethod
    async def put_object(
        self, prefix: str, filename: str, content_type: str, data: bytes
    ) -> str: ...

    @abstractmethod
    async def get_object_info(self, key: str) -> ObjectInfo: ...

    @abstractmethod
    async def delete_object(self, key: str) -> None: ...

    @abstractmethod
    async def list_object_keys(self, prefix: str) -> list[str]: ...
