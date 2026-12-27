from datetime import timedelta

import httpx
import pytest
from authlib.integrations.starlette_client import OAuth

from lumen.core.google import GoogleClient
from lumen.core.google.deps import get_google_client
from lumen.identity.application.oauth import OAuthUserInfo
from lumen.identity.domain.oauth import OAuthProvider
from lumen.identity.presentation.dependencies.adapters import get_google_oauth_client
from lumen.shared.domain.mixins import utcnow

AUTHORIZE_URL = "https://accounts.google.test/o/oauth2/v2/auth"
MEET_SCOPE = "https://www.googleapis.com/auth/meetings.space.created"


@pytest.fixture
def offline_google(app):
    registry = OAuth()
    registry.register(
        name="google",
        client_id="client-id",
        client_secret="client-secret",
        authorize_url=AUTHORIZE_URL,
        access_token_url="https://oauth2.google.test/token",
        client_kwargs={"scope": "openid email profile", "code_challenge_method": "S256"},
    )
    app.state.oauth = registry
    return app


@pytest.fixture
def info() -> OAuthUserInfo:
    return OAuthUserInfo(
        provider=OAuthProvider.GOOGLE,
        provider_user_id="108371829371",
        email="ada@gmail.com",
        full_name="Ada Lovelace",
        photo_url="https://lh3.googleusercontent.com/ada",
        access_token="ya29.a0-access",
        refresh_token="1//0e-refresh",
        token_expires_at=utcnow() + timedelta(hours=1),
        scope="openid email profile",
    )


@pytest.fixture
def meet_info(info) -> OAuthUserInfo:
    return info.model_copy(
        update={"email": "ada.work@gmail.com", "scope": f"openid email profile {MEET_SCOPE}"}
    )


@pytest.fixture
async def integration_consent_started(offline_google, client, signed_in) -> dict[str, str]:
    await client.get("/api/v1/integrations/GOOGLE/connect")
    return signed_in


def google_photo(request: httpx.Request) -> httpx.Response:
    return httpx.Response(200, headers={"content-type": "image/png"}, content=b"png-bytes")


@pytest.fixture
def google_returns(app, info):
    def stub(result=info):
        class FakeClient:
            async def complete(self, request):
                if isinstance(result, Exception):
                    raise result
                return result

        app.dependency_overrides[get_google_oauth_client] = FakeClient
        app.dependency_overrides[get_google_client] = lambda: GoogleClient(
            httpx.AsyncClient(transport=httpx.MockTransport(google_photo)), "id", "secret"
        )
        return app

    return stub


@pytest.fixture
async def google_account(google_returns, client) -> None:
    google_returns()
    await client.get("/api/v1/auth/callback/google")
    await client.post("/api/v1/auth/google/signup", json={"role": "TUTOR"})
    client.cookies.clear()


@pytest.fixture
def google_is_unreachable(app):
    class FakeClient:
        async def start(self, request, redirect_uri):
            raise httpx.ConnectError("google is unreachable")

        async def start_consent(self, request, redirect_uri, scope):
            raise httpx.ConnectError("google is unreachable")

    app.dependency_overrides[get_google_oauth_client] = FakeClient
    return app
