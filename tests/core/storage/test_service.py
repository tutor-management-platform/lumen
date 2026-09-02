import asyncio
import logging
import time
from datetime import timedelta
from uuid import uuid4

import httpx
import pytest
from pydantic import SecretStr

from lumen.core.errors import (
    InvalidInputError,
    ResourceNotFoundError,
    StorageUnavailableError,
)
from lumen.core.storage import ObjectStorage, open_client

PREFIX = f"materials/{uuid4()}"


async def put(url: str, headers: dict[str, str], body: bytes) -> httpx.Response:
    async with httpx.AsyncClient() as client:
        return await client.put(url, content=body, headers=headers)


async def fetch(url: str) -> httpx.Response:
    async with httpx.AsyncClient() as client:
        return await client.get(url)


class TestUpload:
    async def test_round_trip_reports_what_actually_landed(self, storage):
        body = b"%PDF-1.7 grammar notes"
        ticket = await storage.generate_presigned_upload_url(
            PREFIX, "notes.pdf", "application/pdf", len(body)
        )

        response = await put(ticket.url, ticket.required_headers, body)

        assert response.status_code == 200

        stored = await storage.get_object_info(ticket.key)

        assert stored.size_bytes == len(body)
        assert stored.content_type == "application/pdf"

    async def test_refuses_more_bytes_than_the_ticket_was_signed_for(self, storage):
        ticket = await storage.generate_presigned_upload_url(
            PREFIX, "notes.pdf", "application/pdf", 10
        )

        response = await put(ticket.url, {"Content-Type": "application/pdf"}, b"x" * 11)

        assert response.status_code >= 400

        with pytest.raises(ResourceNotFoundError):
            await storage.get_object_info(ticket.key)

    async def test_refuses_a_content_type_other_than_the_signed_one(self, storage):
        body = b"x" * 5
        ticket = await storage.generate_presigned_upload_url(
            PREFIX, "notes.pdf", "application/pdf", len(body)
        )

        response = await put(
            ticket.url, ticket.required_headers | {"Content-Type": "text/plain"}, body
        )

        assert response.status_code >= 400

    async def test_refuses_an_upload_that_omits_the_signed_headers(self, storage):
        body = b"x" * 5
        ticket = await storage.generate_presigned_upload_url(
            PREFIX, "notes.pdf", "application/pdf", len(body)
        )

        response = await put(ticket.url, {}, body)

        assert response.status_code >= 400

    async def test_refuses_the_ticket_once_it_has_expired(self, storage):
        body = b"x" * 5
        ticket = await storage.generate_presigned_upload_url(
            PREFIX,
            "notes.pdf",
            "application/pdf",
            len(body),
            expires_in=timedelta(seconds=1),
        )
        await asyncio.sleep(2)

        response = await put(ticket.url, ticket.required_headers, body)

        assert response.status_code >= 400

    @pytest.mark.parametrize("size", [0, 1])
    async def test_accepts_the_smallest_files(self, storage, size):
        body = b"x" * size
        ticket = await storage.generate_presigned_upload_url(
            PREFIX, "tiny.bin", "application/octet-stream", size
        )

        await put(ticket.url, ticket.required_headers, body)
        stored = await storage.get_object_info(ticket.key)

        assert stored.size_bytes == size

    async def test_rejects_a_declared_size_above_the_ceiling_before_signing(self, storage):
        with pytest.raises(InvalidInputError):
            await storage.generate_presigned_upload_url(
                PREFIX, "big.bin", "application/octet-stream", 104_857_601
            )

    async def test_caps_the_requested_lifetime(self, storage):
        short = await storage.generate_presigned_upload_url(
            PREFIX, "a.pdf", "application/pdf", 1, expires_in=timedelta(hours=9)
        )
        default = await storage.generate_presigned_upload_url(PREFIX, "a.pdf", "application/pdf", 1)

        assert short.expires_at <= default.expires_at


class TestDescribeAndDelete:
    async def test_get_object_info_raises_for_an_unknown_reference(self, storage):
        with pytest.raises(ResourceNotFoundError):
            await storage.get_object_info("materials/nobody/missing.pdf")

    async def test_delete_of_an_unknown_reference_is_quiet(self, storage):
        await storage.delete_object("materials/nobody/missing.pdf")

    async def test_delete_removes_the_file(self, storage):
        body = b"gone soon"
        ticket = await storage.generate_presigned_upload_url(
            PREFIX, "a.txt", "text/plain", len(body)
        )
        await put(ticket.url, ticket.required_headers, body)

        await storage.delete_object(ticket.key)

        with pytest.raises(ResourceNotFoundError):
            await storage.get_object_info(ticket.key)


class TestDownload:
    async def test_serves_the_exact_bytes_without_platform_credentials(self, storage):
        body = b"the original bytes"
        ticket = await storage.generate_presigned_upload_url(
            PREFIX, "a.txt", "text/plain", len(body)
        )
        await put(ticket.url, ticket.required_headers, body)

        url = await storage.generate_presigned_download_url(ticket.key, "a.txt")
        response = await fetch(url)

        assert response.status_code == 200
        assert response.content == body

    async def test_arrives_under_a_cyrillic_name(self, storage):
        body = b"x"
        ticket = await storage.generate_presigned_upload_url(
            PREFIX, "a.pdf", "application/pdf", len(body)
        )
        await put(ticket.url, ticket.required_headers, body)

        url = await storage.generate_presigned_download_url(ticket.key, "отчёт по грамматике.pdf")
        response = await fetch(url)

        disposition = response.headers["content-disposition"]

        assert "filename*=UTF-8''" in disposition
        assert "%D0%BE%D1%82%D1%87" in disposition

    async def test_refuses_the_address_once_it_has_expired(self, storage):
        body = b"x"
        ticket = await storage.generate_presigned_upload_url(
            PREFIX, "a.txt", "text/plain", len(body)
        )
        await put(ticket.url, ticket.required_headers, body)

        url = await storage.generate_presigned_download_url(
            ticket.key, "a.txt", expires_in=timedelta(seconds=1)
        )
        await asyncio.sleep(2)

        assert (await fetch(url)).status_code >= 400

    async def test_stops_serving_once_the_file_is_deleted(self, storage):
        body = b"x"
        ticket = await storage.generate_presigned_upload_url(
            PREFIX, "a.txt", "text/plain", len(body)
        )
        await put(ticket.url, ticket.required_headers, body)
        url = await storage.generate_presigned_download_url(ticket.key, "a.txt")

        await storage.delete_object(ticket.key)

        assert (await fetch(url)).status_code >= 400

    async def test_raises_for_an_unknown_reference(self, storage):
        with pytest.raises(ResourceNotFoundError):
            await storage.generate_presigned_download_url(
                "materials/nobody/missing.pdf", "missing.pdf"
            )


class TestListing:
    async def test_narrows_to_one_owner(self, storage):
        mine, theirs = f"materials/{uuid4()}", f"materials/{uuid4()}"
        for prefix in (mine, mine, theirs):
            ticket = await storage.generate_presigned_upload_url(prefix, "a.txt", "text/plain", 1)
            await put(ticket.url, ticket.required_headers, b"x")

        assert len(await storage.list_object_keys(mine)) == 2
        assert len(await storage.list_object_keys(theirs)) == 1
        assert len(await storage.list_object_keys("materials")) == 3

    async def test_is_empty_rather_than_failing_for_an_unknown_owner(self, storage):
        assert await storage.list_object_keys(f"materials/{uuid4()}") == []


class TestBackendFailures:
    async def test_unreachable_backend_fails_inside_the_ceiling(self, storage_settings):
        unreachable = storage_settings.model_copy(update={"s3_endpoint_url": "http://127.0.0.1:1"})
        started = time.monotonic()

        async with open_client(unreachable) as client:
            service = ObjectStorage(client, unreachable)
            with pytest.raises(StorageUnavailableError):
                await service.get_object_info("materials/x/y.pdf")

        assert time.monotonic() - started < 30

    async def test_refused_credentials_are_not_reported_as_a_missing_file(
        self, storage, storage_settings
    ):
        body = b"x"
        ticket = await storage.generate_presigned_upload_url(
            PREFIX, "a.txt", "text/plain", len(body)
        )
        await put(ticket.url, ticket.required_headers, body)

        wrong = storage_settings.model_copy(update={"s3_secret_access_key": SecretStr("nope")})

        async with open_client(wrong) as client:
            service = ObjectStorage(client, wrong)
            with pytest.raises(StorageUnavailableError):
                await service.get_object_info(ticket.key)


class TestLogHygiene:
    async def test_a_failure_logs_once_without_leaking_the_signature(self, storage, caplog):
        with caplog.at_level(logging.DEBUG), pytest.raises(ResourceNotFoundError):
            await storage.get_object_info("materials/nobody/missing.pdf")

        storage_records = [r for r in caplog.records if r.name == "lumen.core.storage.service"]

        assert len(storage_records) == 1

        text = "\n".join(r.getMessage() for r in caplog.records)

        assert "X-Amz-Signature" not in text
        assert "lumen-test-secret" not in text


class TestPagination:
    async def test_returns_every_reference_past_the_first_page(self, storage, s3_api):
        prefix = f"materials/{uuid4()}"
        keys = [f"{prefix}/{index:05d}.bin" for index in range(1001)]

        for start in range(0, len(keys), 100):
            await asyncio.gather(
                *(
                    s3_api.put_object(Bucket="lumen-test", Key=key, Body=b"x")
                    for key in keys[start : start + 100]
                )
            )

        found = await storage.list_object_keys(prefix)

        assert len(found) == 1001


class TestLargeFile:
    @pytest.mark.slow
    async def test_round_trips_a_hundred_megabytes(self, storage):
        body = b"x" * 104_857_600
        ticket = await storage.generate_presigned_upload_url(
            PREFIX, "big.bin", "application/octet-stream", len(body)
        )

        await put(ticket.url, ticket.required_headers, body)
        stored = await storage.get_object_info(ticket.key)

        assert stored.size_bytes == len(body)

        url = await storage.generate_presigned_download_url(ticket.key, "big.bin")

        assert len((await fetch(url)).content) == len(body)
