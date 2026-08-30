from collections.abc import AsyncIterator, Iterator
from contextlib import suppress

import pytest
from testcontainers.core.container import DockerContainer
from testcontainers.core.wait_strategies import HttpWaitStrategy
from types_aiobotocore_s3 import S3Client

from lumen.core.config import Settings
from lumen.core.storage import ObjectStorage, open_client

ROOT_USER = "lumen-test"
ROOT_PASSWORD = "lumen-test-secret"
BUCKET = "lumen-test"


@pytest.fixture(scope="session")
def minio() -> Iterator[DockerContainer]:
    container = (
        DockerContainer("minio/minio:RELEASE.2025-04-22T22-12-26Z")
        .with_command("server /data")
        .with_env("MINIO_ROOT_USER", ROOT_USER)
        .with_env("MINIO_ROOT_PASSWORD", ROOT_PASSWORD)
        .with_exposed_ports(9000)
        .waiting_for(HttpWaitStrategy(9000, "/minio/health/live"))
    )
    with container:
        yield container


@pytest.fixture(scope="session")
def storage_settings(minio: DockerContainer) -> Settings:
    endpoint = f"http://{minio.get_container_host_ip()}:{minio.get_exposed_port(9000)}"
    return Settings(
        _env_file=None,
        postgres_db="lumen",
        postgres_user="lumen",
        postgres_password="s3cr3t",
        jwt_secret="jwt-secret-long-enough-for-hs256-x",
        session_secret="session-secret-long-enough-for-signing",
        google_client_id="client-id",
        google_client_secret="client-secret",
        oauth_token_encryption_key="SNdLUf62447iFOPdMpivf3hxftozC0oCTYk7F-sboCI=",
        s3_endpoint_url=endpoint,
        s3_access_key_id=ROOT_USER,
        s3_secret_access_key=ROOT_PASSWORD,
        s3_bucket=BUCKET,
    )


@pytest.fixture
async def s3_api(storage_settings: Settings) -> AsyncIterator[S3Client]:
    async with open_client(storage_settings) as api:
        with suppress(api.exceptions.BucketAlreadyOwnedByYou):
            await api.create_bucket(Bucket=BUCKET)

        yield api

        paginator = api.get_paginator("list_objects_v2")
        async for page in paginator.paginate(Bucket=BUCKET):
            for item in page.get("Contents", []):
                await api.delete_object(Bucket=BUCKET, Key=item["Key"])


@pytest.fixture
async def storage(storage_settings: Settings, s3_api: S3Client) -> AsyncIterator[ObjectStorage]:
    async with open_client(storage_settings) as client:
        yield ObjectStorage(client, storage_settings)
