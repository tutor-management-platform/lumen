from unittest.mock import MagicMock

import pytest
from types_aiobotocore_s3 import S3Client

from lumen.core.storage.service import ObjectStorage


@pytest.fixture
def s3() -> MagicMock:
    client = MagicMock(spec=S3Client)
    client.generate_presigned_url.return_value = "https://storage.test/signed"
    client.head_object.return_value = {"ContentLength": 3, "ContentType": "application/pdf"}
    return client


@pytest.fixture
def storage(s3, settings) -> ObjectStorage:
    return ObjectStorage(s3, settings)
