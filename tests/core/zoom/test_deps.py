import httpx

from lumen.core.zoom.deps import get_zoom_client


class TestGetZoomClient:
    async def test_signs_requests_with_the_app_credentials(self, settings):
        async with httpx.AsyncClient() as http_client:
            client = get_zoom_client(http_client, settings)

        assert client.client_id == "zoom-client-id"
        assert client.client_secret == "zoom-client-secret"
