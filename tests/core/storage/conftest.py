from collections.abc import AsyncIterator

import pytest
from types_aiobotocore_s3 import S3Client

from lumen.core.config import Settings
from lumen.core.storage import ObjectStorage, open_client

SETTINGS_BASE = {
    "postgres_db": "lumen",
    "postgres_user": "lumen",
    "postgres_password": "s3cr3t",
    "jwt_secret": "jwt-secret-long-enough-for-hs256-x",
    "session_secret": "session-secret-long-enough-for-signing",
    "google_client_id": "client-id",
    "google_client_secret": "client-secret",
    "oauth_token_encryption_key": "SNdLUf62447iFOPdMpivf3hxftozC0oCTYk7F-sboCI=",
    "s3_access_key_id": "key",
    "s3_secret_access_key": "secret",
    "s3_bucket": "lumen",
}


def build_settings(**overrides) -> Settings:
    return Settings(_env_file=None, **(SETTINGS_BASE | overrides))


@pytest.fixture
async def storage(storage_settings: Settings, s3_api: S3Client) -> AsyncIterator[ObjectStorage]:
    async with open_client(storage_settings) as client:
        yield ObjectStorage(client, storage_settings)
