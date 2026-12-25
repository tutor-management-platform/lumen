import json
from base64 import b64decode
from datetime import timedelta
from urllib.parse import parse_qs, urlparse

import pytest
import sqlalchemy as sa
from authlib.integrations.base_client import OAuthError
from itsdangerous import TimestampSigner
from sqlalchemy.ext.asyncio import AsyncSession

from lumen.core.config import get_settings
from lumen.core.db.session import get_engine
from lumen.core.errors import ExternalServiceError
from lumen.identity.application.oauth import OAuthUserInfo
from lumen.identity.domain.oauth import OAuthConnection, OAuthProvider
from lumen.identity.infrastructure.repositories import SqlAlchemyOAuthConnectionRepository
from lumen.identity.infrastructure.security import FernetTokenEncryptor
from lumen.identity.presentation.dependencies.adapters import get_zoom_oauth_client
from lumen.identity.presentation.dependencies.integrations import get_token_revokers
from lumen.main import OAUTH_SESSION_COOKIE
from lumen.shared.domain.mixins import utcnow

SETTINGS_PAGE = "http://localhost:5173/settings/integrations"
MEET_SCOPE = "https://www.googleapis.com/auth/meetings.space.created"
CALENDAR_SCOPE = "https://www.googleapis.com/auth/calendar.app.created"
CALENDAR_OFF = {"permission": "CALENDAR", "enabled": False}
CONNECT = "/api/integrations/GOOGLE/connect"
CALLBACK = "/api/integrations/GOOGLE/callback"
MEET_PERMISSION = "/api/integrations/GOOGLE/permissions/MEET"


@pytest.fixture
def store_connection(client, signed_in, test_env):
    encryptor = FernetTokenEncryptor(test_env["OAUTH_TOKEN_ENCRYPTION_KEY"])

    async def store(**overrides) -> None:
        user_id = (await client.get("/api/users/me")).json()["id"]
        defaults = {
            "user_id": user_id,
            "provider": OAuthProvider.GOOGLE,
            "provider_user_id": "108371829371",
            "provider_account_email": "ada@gmail.com",
            "access_token": "ya29.access",
            "refresh_token": "1//0e-refresh",
            "token_expires_at": utcnow() + timedelta(hours=1),
            "scope": f"openid email profile {MEET_SCOPE}",
        }
        async with AsyncSession(get_engine()) as session:
            await SqlAlchemyOAuthConnectionRepository(session, encryptor).create(
                OAuthConnection(**(defaults | overrides))
            )
            await session.commit()

    return store


@pytest.fixture
async def student(client) -> None:
    student = {"email": "kid@lumen.io", "password": "s3cret-password"}
    await client.post("/api/auth/register", json=student | {"fullName": "Kid", "role": "STUDENT"})
    await client.post("/api/auth/login", json=student)


class FakeRevoker:
    def __init__(self) -> None:
        self.tokens: list[str] = []
        self.failure: Exception | None = None

    async def revoke_token(self, token: str) -> None:
        self.tokens.append(token)
        if self.failure:
            raise self.failure


@pytest.fixture
def revoker(app) -> FakeRevoker:
    fake = FakeRevoker()
    app.dependency_overrides[get_token_revokers] = lambda: {OAuthProvider.GOOGLE: fake}
    return fake


async def announced_events() -> list[str]:
    async with get_engine().begin() as connection:
        return list((await connection.execute(sa.text("SELECT type FROM outbox"))).scalars())


async def stored_tokens() -> sa.Row:
    async with get_engine().begin() as connection:
        return (
            await connection.execute(
                sa.text(
                    "SELECT provider_user_id, access_token_encrypted, refresh_token_encrypted, "
                    "token_expires_at, scope FROM oauth_connection"
                )
            )
        ).one()


def oauth_session(client) -> dict:
    signer = TimestampSigner(get_settings().session_secret.get_secret_value())
    return json.loads(b64decode(signer.unsign(client.cookies[OAUTH_SESSION_COOKIE])))


def google(body: list[dict]) -> dict:
    [entry] = [item for item in body if item["provider"] == "GOOGLE"]
    return entry


class TestListIntegrations:
    async def test_offers_google_to_a_tutor_who_never_connected_it(self, client, signed_in):
        response = await client.get("/api/integrations")

        assert response.status_code == 200
        assert google(response.json()) == {
            "provider": "GOOGLE",
            "connected": False,
            "accountEmail": None,
            "permissions": [{"permission": "MEET", "enabled": False}, CALENDAR_OFF],
        }

    async def test_reports_a_connection_with_meet_without_its_tokens(
        self, client, store_connection
    ):
        await store_connection()

        response = await client.get("/api/integrations")

        assert google(response.json()) == {
            "provider": "GOOGLE",
            "connected": True,
            "accountEmail": "ada@gmail.com",
            "permissions": [{"permission": "MEET", "enabled": True}, CALENDAR_OFF],
        }
        assert "ya29.access" not in response.text
        assert "1//0e-refresh" not in response.text
        assert MEET_SCOPE not in response.text

    async def test_reports_a_google_sign_in_without_meet(self, client, store_connection):
        await store_connection(scope="openid email profile")

        entry = google((await client.get("/api/integrations")).json())

        assert entry["connected"] is True
        assert entry["permissions"] == [{"permission": "MEET", "enabled": False}, CALENDAR_OFF]

    async def test_refuses_a_student_on_every_tutor_route(self, offline_google, client, student):
        for method, url in [
            ("GET", "/api/integrations"),
            ("GET", CONNECT),
            ("DELETE", MEET_PERMISSION),
        ]:
            assert (await client.request(method, url)).status_code == 403, f"{method} {url}"


class TestConnect:
    @pytest.mark.parametrize(
        ("params", "scope"),
        [
            ({}, f"openid email profile {MEET_SCOPE} {CALENDAR_SCOPE}"),
            ({"permission": "MEET"}, f"openid email profile {MEET_SCOPE}"),
            ({"permission": "CALENDAR"}, f"openid email profile {CALENDAR_SCOPE}"),
        ],
        ids=["every-permission", "meet", "calendar"],
    )
    async def test_asks_for_the_scopes_of_each_permission(
        self, offline_google, client, signed_in, params, scope
    ):
        response = await client.get(CONNECT, params=params)

        assert response.status_code == 302
        assert parse_qs(urlparse(response.headers["location"]).query)["scope"] == [scope]

    async def test_builds_the_consent_request(self, offline_google, client, signed_in):
        response = await client.get(CONNECT)

        query = parse_qs(urlparse(response.headers["location"]).query)
        assert {key: query[key] for key in ("include_granted_scopes", "prompt", "access_type")} == {
            "include_granted_scopes": ["true"],
            "prompt": ["consent"],
            "access_type": ["offline"],
        }
        assert query["redirect_uri"] == ["http://test/api/integrations/GOOGLE/callback"]

    async def test_pins_the_callback_url_when_one_is_configured(
        self, offline_google, client, signed_in, monkeypatch
    ):
        monkeypatch.setattr(
            get_settings(),
            "oauth_integration_redirect_uri",
            "https://api.lumen.io/api/integrations/{provider}/callback",
        )

        response = await client.get(CONNECT)

        query = parse_qs(urlparse(response.headers["location"]).query)
        assert query["redirect_uri"] == ["https://api.lumen.io/api/integrations/GOOGLE/callback"]

    async def test_keeps_the_consent_apart_from_other_providers(
        self, offline_google, client, signed_in
    ):
        user_id = (await client.get("/api/users/me")).json()["id"]

        await client.get(CONNECT, params={"permission": "MEET"})

        assert oauth_session(client)["integration_consent_GOOGLE"] == {
            "user_id": user_id,
            "scope": f"openid email profile {MEET_SCOPE}",
        }

    async def test_sends_the_tutor_back_when_google_cannot_be_reached(
        self, google_is_unreachable, client, signed_in
    ):
        response = await client.get(CONNECT)

        assert response.headers["location"] == f"{SETTINGS_PAGE}?error=oauth_failed"

    @pytest.mark.parametrize(
        "url",
        ["/api/integrations/MICROSOFT/connect", f"{CONNECT}?permission=DRIVE"],
        ids=["unknown-provider", "unknown-permission"],
    )
    async def test_refuses_an_unknown_choice(self, offline_google, client, signed_in, url):
        assert (await client.get(url)).status_code == 400


@pytest.fixture
def connect_google(test_env):
    async def connect(email: str, provider_user_id: str) -> None:
        encryptor = FernetTokenEncryptor(test_env["OAUTH_TOKEN_ENCRYPTION_KEY"])
        async with AsyncSession(get_engine()) as session:
            user_id = (
                await session.execute(
                    sa.text('SELECT id FROM "user" WHERE email = :email'), {"email": email}
                )
            ).scalar_one()
            await SqlAlchemyOAuthConnectionRepository(session, encryptor).create(
                OAuthConnection(
                    user_id=user_id,
                    provider=OAuthProvider.GOOGLE,
                    provider_user_id=provider_user_id,
                )
            )
            await session.commit()

    return connect


async def stored_connection(email: str):
    async with get_engine().begin() as connection:
        return (
            await connection.execute(
                sa.text(
                    "SELECT c.provider_user_id, c.scope FROM oauth_connection c "
                    'JOIN "user" u ON u.id = c.user_id WHERE u.email = :email'
                ),
                {"email": email},
            )
        ).one_or_none()


class TestCallback:
    async def test_links_only_the_requested_scopes_to_the_signed_in_account(
        self, integration_consent_started, google_returns, client, meet_info
    ):
        calendar = "https://www.googleapis.com/auth/calendar.events"
        google_returns(meet_info.model_copy(update={"scope": f"{meet_info.scope} {calendar}"}))

        response = await client.get(CALLBACK)

        row = await stored_connection(integration_consent_started["email"])
        async with get_engine().begin() as connection:
            users = (await connection.execute(sa.text('SELECT count(*) FROM "user"'))).scalar_one()
        assert response.status_code == 302
        assert response.headers["location"] == f"{SETTINGS_PAGE}?connected=GOOGLE"
        assert "access_token=" not in response.headers.get("set-cookie", "")
        assert (row.provider_user_id, row.scope) == ("108371829371", meet_info.scope)
        assert users == 1
        assert await announced_events() == ["IntegrationPermissionsChanged"]
        me = (await client.get("/api/users/me")).json()
        assert me["email"] == integration_consent_started["email"]

    async def test_refuses_a_google_account_linked_to_someone_else(
        self, integration_consent_started, google_returns, client, meet_info, connect_google
    ):
        await client.post(
            "/api/auth/register",
            json={
                "email": "eve@lumen.io",
                "password": "s3cret-password",
                "fullName": "Eve",
                "role": "TUTOR",
            },
        )
        await connect_google("eve@lumen.io", "108371829371")
        google_returns(meet_info)

        response = await client.get(CALLBACK)

        assert response.headers["location"] == f"{SETTINGS_PAGE}?error=account_conflict"
        assert await stored_connection(integration_consent_started["email"]) is None

    async def test_refuses_a_second_google_account(
        self, integration_consent_started, google_returns, client, meet_info, connect_google
    ):
        """GIVEN a tutor with a Google account connected
        WHEN the tutor connects another Google account in the settings
        THEN the page shows the account conflict and the first account stays connected"""
        email = integration_consent_started["email"]
        await connect_google(email, "another-google-account")
        google_returns(meet_info)

        response = await client.get(CALLBACK)

        assert response.headers["location"] == f"{SETTINGS_PAGE}?error=account_conflict"
        assert (await stored_connection(email)).provider_user_id == "another-google-account"

    async def test_tells_the_settings_page_the_tutor_declined(
        self, integration_consent_started, google_returns, client
    ):
        google_returns(OAuthError(error="access_denied"))

        response = await client.get(CALLBACK)

        assert response.headers["location"] == f"{SETTINGS_PAGE}?error=cancelled"

    async def test_refuses_a_callback_nobody_started(
        self, signed_in, google_returns, client, meet_info
    ):
        google_returns(meet_info)

        response = await client.get(CALLBACK)

        assert response.headers["location"] == f"{SETTINGS_PAGE}?error=oauth_failed"
        assert await stored_connection(signed_in["email"]) is None

    async def test_the_consent_works_once(
        self, integration_consent_started, google_returns, client, meet_info
    ):
        google_returns(meet_info)
        await client.get(CALLBACK)

        response = await client.get(CALLBACK)

        assert response.headers["location"] == f"{SETTINGS_PAGE}?error=oauth_failed"

    async def test_refuses_an_unknown_provider(self, client, signed_in):
        assert (await client.get("/api/integrations/MICROSOFT/callback")).status_code == 400


class TestDisablePermission:
    async def test_revokes_and_forgets_the_grant_but_keeps_the_account_link(
        self, client, store_connection, revoker
    ):
        await store_connection()

        response = await client.delete(MEET_PERMISSION)

        row = await stored_tokens()
        entry = google((await client.get("/api/integrations")).json())
        assert response.status_code == 204
        assert revoker.tokens == ["1//0e-refresh"]
        assert await announced_events() == ["IntegrationPermissionsChanged"]
        assert tuple(row) == ("108371829371", None, None, None, None)
        assert entry["connected"] is True
        assert entry["permissions"] == [{"permission": "MEET", "enabled": False}, CALENDAR_OFF]

    async def test_forgets_the_tokens_when_google_refuses_the_revoke(
        self, client, store_connection, revoker
    ):
        await store_connection()
        revoker.failure = ExternalServiceError("Google answered 503")

        response = await client.delete(MEET_PERMISSION)

        assert response.status_code == 204
        assert (await stored_tokens()).refresh_token_encrypted is None

    async def test_answers_204_with_nothing_to_disable(self, client, signed_in, revoker):
        response = await client.delete(MEET_PERMISSION)

        assert response.status_code == 204
        assert revoker.tokens == []

    async def test_leaves_another_tutors_connection_alone(self, client, store_connection, revoker):
        await store_connection()
        eve = {"email": "eve@lumen.io", "password": "s3cret-password"}
        await client.post("/api/auth/register", json=eve | {"fullName": "Eve", "role": "TUTOR"})
        await client.post("/api/auth/login", json=eve)

        await client.delete(MEET_PERMISSION)

        assert revoker.tokens == []
        assert (await stored_tokens()).refresh_token_encrypted is not None


ZOOM_SCOPE = "user:read:user meeting:write:meeting"
ZOOM_CONNECT = "/api/integrations/ZOOM/connect"
ZOOM_CALLBACK = "/api/integrations/ZOOM/callback"
ZOOM_MEETING_PERMISSION = "/api/integrations/ZOOM/permissions/ZOOM_MEETING"


def zoom(body: list[dict]) -> dict:
    [entry] = [item for item in body if item["provider"] == "ZOOM"]
    return entry


@pytest.fixture
def zoom_info() -> OAuthUserInfo:
    return OAuthUserInfo(
        provider=OAuthProvider.ZOOM,
        provider_user_id="KDcuGIm1QgePTO8WbOqwIQ",
        email="ada@zoom.example",
        access_token="zoom-access",
        refresh_token="zoom-refresh",
        token_expires_at=utcnow() + timedelta(hours=1),
        scope=ZOOM_SCOPE,
    )


@pytest.fixture
def zoom_returns(app):
    def stub(result: OAuthUserInfo | Exception) -> None:
        class FakeClient:
            async def complete(self, request):
                if isinstance(result, Exception):
                    raise result
                return result

        app.dependency_overrides[get_zoom_oauth_client] = FakeClient

    return stub


@pytest.fixture
async def zoom_consent_started(client, signed_in) -> dict[str, str]:
    await client.get(ZOOM_CONNECT)
    return signed_in


class TestZoom:
    async def test_offers_zoom_next_to_google(self, client, signed_in):
        body = (await client.get("/api/integrations")).json()

        assert [entry["provider"] for entry in body] == ["GOOGLE", "ZOOM"]
        assert zoom(body) == {
            "provider": "ZOOM",
            "connected": False,
            "accountEmail": None,
            "permissions": [{"permission": "ZOOM_MEETING", "enabled": False}],
        }

    async def test_sends_the_tutor_to_zoom_with_pkce(self, client, signed_in):
        response = await client.get(ZOOM_CONNECT)

        assert response.status_code == 302
        location = urlparse(response.headers["location"])
        query = parse_qs(location.query)
        assert f"{location.scheme}://{location.netloc}{location.path}" == (
            "https://zoom.us/oauth/authorize"
        )
        assert query["scope"] == [ZOOM_SCOPE]
        assert query["code_challenge_method"] == ["S256"]
        assert query["redirect_uri"] == ["http://test/api/integrations/ZOOM/callback"]
        assert "prompt" not in query
        assert "access_type" not in query

    async def test_links_zoom_to_the_tutor(
        self, zoom_consent_started, zoom_returns, client, zoom_info
    ):
        zoom_returns(zoom_info)

        response = await client.get(ZOOM_CALLBACK)

        assert response.headers["location"] == f"{SETTINGS_PAGE}?connected=ZOOM"
        entry = zoom((await client.get("/api/integrations")).json())
        assert entry["connected"] is True
        assert entry["accountEmail"] == "ada@zoom.example"
        assert entry["permissions"] == [{"permission": "ZOOM_MEETING", "enabled": True}]

    async def test_keeps_the_google_link_apart(
        self, zoom_consent_started, zoom_returns, client, store_connection, zoom_info
    ):
        await store_connection()
        zoom_returns(zoom_info)

        await client.get(ZOOM_CALLBACK)

        body = (await client.get("/api/integrations")).json()
        assert {"permission": "MEET", "enabled": True} in google(body)["permissions"]
        assert zoom(body)["connected"] is True

    async def test_sends_the_tutor_back_when_zoom_fails(
        self, zoom_consent_started, zoom_returns, client
    ):
        zoom_returns(ExternalServiceError("Zoom answered 500 on GET /users/me"))

        response = await client.get(ZOOM_CALLBACK)

        assert response.status_code == 302
        assert response.headers["location"].startswith(f"{SETTINGS_PAGE}?error=")
        assert zoom((await client.get("/api/integrations")).json())["connected"] is False

    async def test_turning_meetings_off_revokes_the_zoom_grant(self, app, client, store_connection):
        await store_connection(
            provider=OAuthProvider.ZOOM,
            provider_user_id="KDcuGIm1QgePTO8WbOqwIQ",
            provider_account_email="ada@zoom.example",
            access_token="zoom-access",
            refresh_token="zoom-refresh",
            scope=ZOOM_SCOPE,
        )
        fake = FakeRevoker()
        app.dependency_overrides[get_token_revokers] = lambda: {OAuthProvider.ZOOM: fake}

        response = await client.delete(ZOOM_MEETING_PERMISSION)

        assert response.status_code == 204
        assert fake.tokens == ["zoom-refresh"]
        entry = zoom((await client.get("/api/integrations")).json())
        assert entry["permissions"] == [{"permission": "ZOOM_MEETING", "enabled": False}]
