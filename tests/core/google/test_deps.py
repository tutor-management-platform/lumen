import httpx

from lumen.core.google.deps import get_google_client


class TestGetGoogleClient:
    async def test_signs_requests_with_the_app_credentials(self, settings):
        async with httpx.AsyncClient() as http_client:
            client = get_google_client(http_client, settings)

        assert client.client_id == "client-id"
        assert client.client_secret == "client-secret"
