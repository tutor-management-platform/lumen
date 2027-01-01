from __future__ import annotations

import asyncio
import logging
import time
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from datetime import UTC, datetime, timedelta
from typing import TYPE_CHECKING

from botocore.exceptions import BotoCoreError, ClientError

from lumen.core.config import Settings
from lumen.core.storage.file_storage import FileStorage
from lumen.core.storage.objects import ObjectInfo, PresignedUpload, build_key, content_disposition
from lumen.shared.errors import InvalidInputError, ResourceNotFoundError, StorageUnavailableError

if TYPE_CHECKING:
    from types_aiobotocore_s3 import S3Client

log = logging.getLogger(__name__)


@asynccontextmanager
async def _storage_call(operation: str, key: str) -> AsyncIterator[None]:
    started = time.monotonic()
    try:
        async with asyncio.timeout(30):
            yield
    except (ClientError, BotoCoreError, TimeoutError) as error:
        log.warning(
            "storage %s failed for %s: %s after %.0f ms",
            operation,
            key,
            type(error).__name__,
            (time.monotonic() - started) * 1000,
        )
        if isinstance(error, ClientError):
            code = str(error.response.get("Error", {}).get("Code", ""))
            status = error.response.get("ResponseMetadata", {}).get("HTTPStatusCode")
            if code in {"404", "NoSuchKey", "NotFound"} or status == 404:
                raise ResourceNotFoundError("Stored file", key) from error
            raise StorageUnavailableError(f"storage {operation} failed: {code}") from error
        raise StorageUnavailableError(f"storage {operation} failed") from error


class S3FileStorage(FileStorage):
    def __init__(self, client: S3Client, settings: Settings) -> None:
        self._client = client
        self._bucket = settings.s3_bucket
        self._max_age = settings.s3_presigned_url_max_age
        self._max_upload_bytes = settings.s3_max_upload_bytes

    def _lifetime(self, requested: timedelta | None) -> timedelta:
        if requested is None:
            return self._max_age
        if requested <= timedelta():
            raise InvalidInputError("expires_in must be positive")
        return min(requested, self._max_age)

    def _prepare_key(self, prefix: str, filename: str, size_bytes: int) -> str:
        if not 0 <= size_bytes <= self._max_upload_bytes:
            raise InvalidInputError(
                f"size must be between 0 and {self._max_upload_bytes} bytes, got {size_bytes}"
            )

        key = build_key(prefix, filename)
        if len(key) > 512:
            raise InvalidInputError(f"key would exceed 512 characters: {len(key)}")
        return key

    async def generate_presigned_upload_url(
        self,
        prefix: str,
        filename: str,
        content_type: str,
        size_bytes: int,
        expires_in: timedelta | None = None,
    ) -> PresignedUpload:
        key = self._prepare_key(prefix, filename, size_bytes)
        lifetime = self._lifetime(expires_in)

        async with _storage_call("generate_presigned_upload_url", key):
            url = await self._client.generate_presigned_url(
                "put_object",
                Params={
                    "Bucket": self._bucket,
                    "Key": key,
                    "ContentType": content_type,
                    "ContentLength": size_bytes,
                },
                ExpiresIn=int(lifetime.total_seconds()),
            )

        return PresignedUpload(
            key=key,
            url=url,
            required_headers={"Content-Type": content_type, "Content-Length": str(size_bytes)},
            expires_at=datetime.now(UTC) + lifetime,
        )

    async def generate_presigned_download_url(
        self,
        key: str,
        filename: str,
        expires_in: timedelta | None = None,
        *,
        inline: bool = False,
        check_exists: bool = True,
    ) -> str:
        if check_exists:
            await self.get_object_info(key)
        lifetime = self._lifetime(expires_in)

        async with _storage_call("generate_presigned_download_url", key):
            return await self._client.generate_presigned_url(
                "get_object",
                Params={
                    "Bucket": self._bucket,
                    "Key": key,
                    "ResponseContentDisposition": content_disposition(filename, inline=inline),
                },
                ExpiresIn=int(lifetime.total_seconds()),
            )

    async def put_object(self, prefix: str, filename: str, content_type: str, data: bytes) -> str:
        key = self._prepare_key(prefix, filename, len(data))

        async with _storage_call("put_object", key):
            await self._client.put_object(
                Bucket=self._bucket,
                Key=key,
                Body=data,
                ContentType=content_type,
            )

        return key

    async def get_object_info(self, key: str) -> ObjectInfo:
        async with _storage_call("get_object_info", key):
            response = await self._client.head_object(Bucket=self._bucket, Key=key)

        return ObjectInfo(
            key=key,
            size_bytes=response["ContentLength"],
            content_type=response.get("ContentType", "application/octet-stream"),
        )

    async def delete_object(self, key: str) -> None:
        async with _storage_call("delete_object", key):
            await self._client.delete_object(Bucket=self._bucket, Key=key)

    async def list_object_keys(self, prefix: str) -> list[str]:
        normalised = f"{prefix.strip('/')}/"

        async with _storage_call("list_object_keys", normalised):
            paginator = self._client.get_paginator("list_objects_v2")

            return [
                item["Key"]
                async for page in paginator.paginate(Bucket=self._bucket, Prefix=normalised)
                for item in page.get("Contents", [])
                if "Key" in item
            ]
