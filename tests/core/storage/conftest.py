from collections.abc import AsyncIterator

import pytest
from types_aiobotocore_s3 import S3Client

from lumen.core.config import Settings
from lumen.core.storage import ObjectStorage, open_client


@pytest.fixture
async def storage(storage_settings: Settings, s3_api: S3Client) -> AsyncIterator[ObjectStorage]:
    async with open_client(storage_settings) as client:
        yield ObjectStorage(client, storage_settings)
