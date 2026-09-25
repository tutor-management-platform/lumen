from lumen.core.storage import open_client

from .conftest import build_settings


class TestAddressing:
    async def test_hosted_storage_signs_for_the_bucket_hostname(self):
        async with open_client(build_settings()) as client:
            assert client.meta.config.s3["addressing_style"] == "virtual"

    async def test_an_s3_compatible_server_keeps_the_bucket_in_the_path(self):
        settings = build_settings(s3_endpoint_url="http://localhost:9000")

        async with open_client(settings) as client:
            assert client.meta.config.s3["addressing_style"] == "path"


class TestCredentials:
    async def test_configured_keys_sign_the_url(self):
        settings = build_settings(s3_access_key_id="CONFIGURED")

        async with open_client(settings) as client:
            url = await client.generate_presigned_url(
                "get_object", Params={"Bucket": settings.s3_bucket, "Key": "materials/a.pdf"}
            )

        assert "CONFIGURED" in url

    # Nothing is configured in deployment, so botocore walks its own chain and
    # ends at the instance role. Here the environment stands in for the role.
    async def test_no_configured_keys_defers_to_the_surrounding_credentials(self, monkeypatch):
        monkeypatch.setenv("AWS_ACCESS_KEY_ID", "AMBIENT")
        monkeypatch.setenv("AWS_SECRET_ACCESS_KEY", "ambient-secret")
        settings = build_settings(s3_access_key_id=None, s3_secret_access_key=None)

        async with open_client(settings) as client:
            url = await client.generate_presigned_url(
                "get_object", Params={"Bucket": settings.s3_bucket, "Key": "materials/a.pdf"}
            )

        assert "AMBIENT" in url
