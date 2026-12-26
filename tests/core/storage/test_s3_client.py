from lumen.core.storage import open_client


class TestAddressing:
    async def test_hosted_storage_signs_for_the_bucket_hostname(self, settings):
        async with open_client(settings) as client:
            assert client.meta.config.s3["addressing_style"] == "virtual"

    async def test_an_s3_compatible_server_keeps_the_bucket_in_the_path(self, settings):
        settings = settings.model_copy(update={"s3_endpoint_url": "http://localhost:9000"})

        async with open_client(settings) as client:
            assert client.meta.config.s3["addressing_style"] == "path"


async def test_configured_keys_sign_the_url(settings):
    settings = settings.model_copy(update={"s3_access_key_id": "CONFIGURED"})

    async with open_client(settings) as client:
        url = await client.generate_presigned_url(
            "get_object", Params={"Bucket": settings.s3_bucket, "Key": "materials/a.pdf"}
        )

    assert "CONFIGURED" in url
