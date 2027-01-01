from datetime import timedelta

import pytest
from botocore.exceptions import ClientError, EndpointConnectionError

from lumen.core.storage.s3 import S3FileStorage
from lumen.shared.errors import InvalidInputError, ResourceNotFoundError, StorageUnavailableError

KEY = "materials/a.pdf"


def client_error(code: str, status: int) -> ClientError:
    return ClientError(
        {"Error": {"Code": code}, "ResponseMetadata": {"HTTPStatusCode": status}}, "HeadObject"
    )


@pytest.fixture
def small(s3, settings) -> S3FileStorage:
    return S3FileStorage(
        s3,
        settings.model_copy(
            update={"s3_max_upload_bytes": 10, "s3_presigned_url_max_age": timedelta(minutes=15)}
        ),
    )


class TestFailures:
    # GIVEN an S3 client that answers in one of the ways that mean a missing object
    # WHEN the object is looked up
    # THEN it is reported as not found
    @pytest.mark.parametrize(
        "error",
        [client_error("NoSuchKey", 404), client_error("404", 404), client_error("", 404)],
        ids=["no-such-key", "code-404", "status-404"],
    )
    async def test_reports_a_missing_object_as_not_found(self, storage, s3, error):
        s3.head_object.side_effect = error

        with pytest.raises(ResourceNotFoundError):
            await storage.get_object_info(KEY)

    # GIVEN an S3 client that refuses, cannot connect or times out
    # WHEN an object is deleted
    # THEN the storage is reported as unavailable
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

    # GIVEN an object that does not exist
    # WHEN a download link is requested
    # THEN it is reported as not found, and no link is signed
    async def test_checks_the_object_exists_before_signing_a_download(self, storage, s3):
        s3.head_object.side_effect = client_error("NoSuchKey", 404)

        with pytest.raises(ResourceNotFoundError):
            await storage.generate_presigned_download_url(KEY, "a.pdf")

        s3.generate_presigned_url.assert_not_awaited()

    # GIVEN a caller that does not need the object to exist
    # WHEN a download link is requested
    # THEN it is signed without a request to S3
    async def test_signs_without_looking_the_object_up(self, storage, s3):
        url = await storage.generate_presigned_download_url(KEY, "a.pdf", check_exists=False)

        assert url == "https://storage.test/signed"
        s3.head_object.assert_not_awaited()


class TestLimits:
    # GIVEN a storage with a limit of 10 bytes
    # WHEN an object of 11 bytes is stored
    # THEN the size is refused, and nothing is sent to S3
    async def test_refuses_an_object_over_the_size_limit(self, small, s3):
        with pytest.raises(InvalidInputError, match="size"):
            await small.put_object("materials", "a.pdf", "application/pdf", b"x" * 11)

        s3.put_object.assert_not_awaited()

    # GIVEN a storage with a limit of 10 bytes
    # WHEN an upload link is requested for a negative size or for 11 bytes
    # THEN the size is refused, and no link is signed
    @pytest.mark.parametrize("size", [-1, 11], ids=["negative", "over-the-limit"])
    async def test_refuses_an_upload_outside_the_size_limit(self, small, s3, size):
        with pytest.raises(InvalidInputError, match="size"):
            await small.generate_presigned_upload_url("materials", "a.pdf", "application/pdf", size)

        s3.generate_presigned_url.assert_not_awaited()

    # GIVEN a prefix that makes the key longer than 512 characters
    # WHEN an object is stored under it
    # THEN the key is refused, and nothing is sent to S3
    async def test_refuses_a_key_longer_than_the_column(self, storage, s3):
        with pytest.raises(InvalidInputError, match="512"):
            await storage.put_object("x" * 500, "a.pdf", "application/pdf", b"pdf")

        s3.put_object.assert_not_awaited()

    # GIVEN a storage whose links live for at most 15 minutes
    # WHEN a download link is requested with no lifetime, a shorter or a longer one
    # THEN the link lives for the requested time, but never longer than the limit
    @pytest.mark.parametrize(
        ("requested", "seconds"),
        [(None, 900), (timedelta(minutes=5), 300), (timedelta(days=1), 900)],
        ids=["default", "shorter", "capped"],
    )
    async def test_signs_for_at_most_the_configured_lifetime(self, small, s3, requested, seconds):
        await small.generate_presigned_download_url(KEY, "a.pdf", requested)

        assert s3.generate_presigned_url.await_args.kwargs["ExpiresIn"] == seconds

    # GIVEN a lifetime of zero or less
    # WHEN a download link is requested with it
    # THEN the lifetime is refused
    @pytest.mark.parametrize(
        "requested", [timedelta(), timedelta(seconds=-1)], ids=["zero", "negative"]
    )
    async def test_refuses_a_lifetime_that_is_not_positive(self, small, requested):
        with pytest.raises(InvalidInputError, match="expires_in"):
            await small.generate_presigned_download_url(KEY, "a.pdf", requested)


class TestOperations:
    # GIVEN a file type and size
    # WHEN an upload link is requested
    # THEN the link is signed for exactly this type and size, and the client is told to send them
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

    # GIVEN a stored object and a file name
    # WHEN an inline download link is requested
    # THEN the link is signed for this object, and the browser shows it under this name
    async def test_signs_a_download_under_the_given_name(self, storage, s3, settings):
        url = await storage.generate_presigned_download_url(KEY, "notes.pdf", inline=True)

        params = s3.generate_presigned_url.await_args.kwargs["Params"]
        assert url == "https://storage.test/signed"
        assert params["Bucket"] == settings.s3_bucket
        assert params["Key"] == KEY
        assert params["ResponseContentDisposition"].startswith("inline")
        assert "notes.pdf" in params["ResponseContentDisposition"]

    # GIVEN the content of a file
    # WHEN it is stored
    # THEN it is sent to the bucket with its type under a new key, and the key is returned
    async def test_stores_an_object_under_a_fresh_key(self, storage, s3, settings):
        key = await storage.put_object("materials", "a.pdf", "application/pdf", b"pdf")

        s3.put_object.assert_awaited_once_with(
            Bucket=settings.s3_bucket, Key=key, Body=b"pdf", ContentType="application/pdf"
        )
        assert key.startswith("materials/")

    # GIVEN a stored object without a content type
    # WHEN its details are read
    # THEN the size is returned with the general binary type
    async def test_reads_the_size_and_type_of_an_object(self, storage, s3):
        s3.head_object.return_value = {"ContentLength": 7}

        info = await storage.get_object_info(KEY)

        assert (info.key, info.size_bytes, info.content_type) == (
            KEY,
            7,
            "application/octet-stream",
        )

    # GIVEN a list of objects that S3 returns in several pages, one of them empty
    # WHEN the keys under a prefix are listed
    # THEN the keys of all pages are returned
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
