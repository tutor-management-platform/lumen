from datetime import timedelta

import pytest
from botocore.exceptions import ClientError, EndpointConnectionError

from lumen.core.errors import InvalidInputError, ResourceNotFoundError, StorageUnavailableError
from lumen.core.storage.service import ObjectStorage

KEY = "materials/a.pdf"


def client_error(code: str, status: int) -> ClientError:
    return ClientError(
        {"Error": {"Code": code}, "ResponseMetadata": {"HTTPStatusCode": status}}, "HeadObject"
    )


@pytest.fixture
def small(s3, settings) -> ObjectStorage:
    return ObjectStorage(
        s3,
        settings.model_copy(
            update={"s3_max_upload_bytes": 10, "s3_presigned_url_max_age": timedelta(minutes=15)}
        ),
    )


class TestFailures:
    @pytest.mark.parametrize(
        "error",
        [client_error("NoSuchKey", 404), client_error("404", 404), client_error("", 404)],
        ids=["no-such-key", "code-404", "status-404"],
    )
    async def test_reports_a_missing_object_as_not_found(self, storage, s3, error):
        s3.head_object.side_effect = error

        with pytest.raises(ResourceNotFoundError):
            await storage.get_object_info(KEY)

    @pytest.mark.parametrize(
        "error",
        [
            client_error("AccessDenied", 403),
            EndpointConnectionError(endpoint_url="https://s3.test"),
            TimeoutError(),
        ],
        ids=["refused", "unreachable", "timeout"],
    )
    async def test_reports_any_other_failure_as_unavailable(self, storage, s3, error):
        s3.delete_object.side_effect = error

        with pytest.raises(StorageUnavailableError):
            await storage.delete_object(KEY)

    async def test_checks_the_object_exists_before_signing_a_download(self, storage, s3):
        s3.head_object.side_effect = client_error("NoSuchKey", 404)

        with pytest.raises(ResourceNotFoundError):
            await storage.generate_presigned_download_url(KEY, "a.pdf")

        s3.generate_presigned_url.assert_not_awaited()


class TestLimits:
    async def test_refuses_an_object_over_the_size_limit(self, small, s3):
        with pytest.raises(InvalidInputError, match="size"):
            await small.put_object("materials", "a.pdf", "application/pdf", b"x" * 11)

        s3.put_object.assert_not_awaited()

    @pytest.mark.parametrize("size", [-1, 11], ids=["negative", "over-the-limit"])
    async def test_refuses_an_upload_outside_the_size_limit(self, small, s3, size):
        with pytest.raises(InvalidInputError, match="size"):
            await small.generate_presigned_upload_url("materials", "a.pdf", "application/pdf", size)

        s3.generate_presigned_url.assert_not_awaited()

    async def test_refuses_a_key_longer_than_the_column(self, storage, s3):
        with pytest.raises(InvalidInputError, match="512"):
            await storage.put_object("x" * 500, "a.pdf", "application/pdf", b"pdf")

        s3.put_object.assert_not_awaited()

    @pytest.mark.parametrize(
        ("requested", "seconds"),
        [(None, 900), (timedelta(minutes=5), 300), (timedelta(days=1), 900)],
        ids=["default", "shorter", "capped"],
    )
    async def test_signs_for_at_most_the_configured_lifetime(self, small, s3, requested, seconds):
        await small.generate_presigned_download_url(KEY, "a.pdf", requested)

        assert s3.generate_presigned_url.await_args.kwargs["ExpiresIn"] == seconds

    @pytest.mark.parametrize(
        "requested", [timedelta(), timedelta(seconds=-1)], ids=["zero", "negative"]
    )
    async def test_refuses_a_lifetime_that_is_not_positive(self, small, requested):
        with pytest.raises(InvalidInputError, match="expires_in"):
            await small.generate_presigned_download_url(KEY, "a.pdf", requested)


class TestOperations:
    async def test_signs_an_upload_for_the_exact_type_and_size(self, storage, s3, settings):
        upload = await storage.generate_presigned_upload_url(
            "materials", "a.pdf", "application/pdf", 3
        )

        params = s3.generate_presigned_url.await_args.kwargs["Params"]
        assert params == {
            "Bucket": settings.s3_bucket,
            "Key": upload.key,
            "ContentType": "application/pdf",
            "ContentLength": 3,
        }
        assert upload.url == "https://storage.test/signed"
        assert upload.required_headers == {"Content-Type": "application/pdf", "Content-Length": "3"}

    async def test_signs_a_download_under_the_given_name(self, storage, s3, settings):
        url = await storage.generate_presigned_download_url(KEY, "notes.pdf", inline=True)

        params = s3.generate_presigned_url.await_args.kwargs["Params"]
        assert url == "https://storage.test/signed"
        assert params["Bucket"] == settings.s3_bucket
        assert params["Key"] == KEY
        assert params["ResponseContentDisposition"].startswith("inline")
        assert "notes.pdf" in params["ResponseContentDisposition"]

    async def test_stores_an_object_under_a_fresh_key(self, storage, s3, settings):
        key = await storage.put_object("materials", "a.pdf", "application/pdf", b"pdf")

        s3.put_object.assert_awaited_once_with(
            Bucket=settings.s3_bucket, Key=key, Body=b"pdf", ContentType="application/pdf"
        )
        assert key.startswith("materials/")

    async def test_reads_the_size_and_type_of_an_object(self, storage, s3):
        s3.head_object.return_value = {"ContentLength": 7}

        info = await storage.get_object_info(KEY)

        assert (info.key, info.size_bytes, info.content_type) == (
            KEY,
            7,
            "application/octet-stream",
        )

    async def test_lists_the_keys_of_every_page_under_the_prefix(self, storage, s3, settings):
        async def pages(**_):
            yield {"Contents": [{"Key": "materials/a.pdf"}, {"Size": 1}]}
            yield {}
            yield {"Contents": [{"Key": "materials/b.pdf"}]}

        s3.get_paginator.return_value.paginate.side_effect = pages

        keys = await storage.list_object_keys("/materials/")

        assert keys == ["materials/a.pdf", "materials/b.pdf"]
        s3.get_paginator.return_value.paginate.assert_called_once_with(
            Bucket=settings.s3_bucket, Prefix="materials/"
        )
