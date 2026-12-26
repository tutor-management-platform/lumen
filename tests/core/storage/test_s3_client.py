from urllib.parse import urlsplit

from lumen.core.storage import open_client


# GIVEN the storage settings
# WHEN a client signs a link to an object
# THEN the bucket is in the hostname of the link and not in its path
async def test_signs_for_the_bucket_hostname(settings):
    async with open_client(settings) as client:
        url = await client.generate_presigned_url(
            "get_object", Params={"Bucket": settings.s3_bucket, "Key": "materials/a.pdf"}
        )

    assert urlsplit(url).hostname.startswith(f"{settings.s3_bucket}.s3.")
    assert urlsplit(url).path == "/materials/a.pdf"


# GIVEN an access key in the settings
# WHEN a client signs a link
# THEN the link is signed with this key
async def test_configured_keys_sign_the_url(settings):
    settings = settings.model_copy(update={"s3_access_key_id": "CONFIGURED"})

    async with open_client(settings) as client:
        url = await client.generate_presigned_url(
            "get_object", Params={"Bucket": settings.s3_bucket, "Key": "materials/a.pdf"}
        )

    assert "CONFIGURED" in url
