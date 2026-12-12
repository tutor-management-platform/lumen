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
from lumen.identity.domain.entities import OAuthConnection
from lumen.identity.domain.enums import OAuthProvider
from lumen.identity.infrastructure.db.repositories import SqlAlchemyOAuthConnectionRepository
from lumen.identity.infrastructure.security import FernetTokenEncryptor
from lumen.identity.presentation.api.dependencies import get_token_revokers
from lumen.main import OAUTH_SESSION_COOKIE
from lumen.shared.domain.mixins import utcnow

SETTINGS_PAGE = "http://localhost:5173/settings"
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

    async def revoke(self, token: str) -> None:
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

    async def test_reports_a_connection_with_meet(self, client, store_connection):
        await store_connection()

        entry = google((await client.get("/api/integrations")).json())

        assert entry["connected"] is True
        assert entry["accountEmail"] == "ada@gmail.com"
        assert entry["permissions"] == [{"permission": "MEET", "enabled": True}, CALENDAR_OFF]

    async def test_reports_a_google_sign_in_without_meet(self, client, store_connection):
        await store_connection(scope="openid email profile")

        entry = google((await client.get("/api/integrations")).json())

        assert entry["connected"] is True
        assert entry["permissions"] == [{"permission": "MEET", "enabled": False}, CALENDAR_OFF]

    async def test_never_returns_tokens(self, client, store_connection):
        await store_connection()

        response = await client.get("/api/integrations")

        assert "ya29.access" not in response.text
        assert "1//0e-refresh" not in response.text
        assert MEET_SCOPE not in response.text

    async def test_requires_authentication(self, client):
        assert (await client.get("/api/integrations")).status_code == 401

    async def test_refuses_a_student(self, client, student):
        assert (await client.get("/api/integrations")).status_code == 403


class TestConnect:
    async def test_needs_a_signed_in_tutor(self, offline_google, client):
        assert (await client.get(CONNECT)).status_code == 401

    async def test_refuses_a_student(self, offline_google, client, student):
        assert (await client.get(CONNECT)).status_code == 403

    async def test_asks_for_every_permission_by_default(self, offline_google, client, signed_in):
        response = await client.get(CONNECT)

        assert response.status_code == 302
        query = parse_qs(urlparse(response.headers["location"]).query)
        assert query["scope"] == [f"openid email profile {MEET_SCOPE} {CALENDAR_SCOPE}"]

    async def test_asks_for_the_chosen_permission(self, offline_google, client, signed_in):
        response = await client.get(CONNECT, params={"permission": "MEET"})

        query = parse_qs(urlparse(response.headers["location"]).query)
        assert query["scope"] == [f"openid email profile {MEET_SCOPE}"]

    async def test_asks_for_no_calendar_access_with_meet_alone(
        self, offline_google, client, signed_in
    ):
        response = await client.get(CONNECT, params={"permission": "MEET"})

        assert "calendar" not in response.headers["location"]

    async def test_asks_only_for_app_created_calendars(self, offline_google, client, signed_in):
        response = await client.get(CONNECT, params={"permission": "CALENDAR"})

        query = parse_qs(urlparse(response.headers["location"]).query)
        assert query["scope"] == [f"openid email profile {CALENDAR_SCOPE}"]

    async def test_keeps_the_scopes_granted_earlier(self, offline_google, client, signed_in):
        response = await client.get(CONNECT)

        query = parse_qs(urlparse(response.headers["location"]).query)
        assert query["include_granted_scopes"] == ["true"]

    async def test_forces_consent_so_google_issues_a_refresh_token(
        self, offline_google, client, signed_in
    ):
        response = await client.get(CONNECT)

        query = parse_qs(urlparse(response.headers["location"]).query)
        assert query["prompt"] == ["consent"]
        assert query["access_type"] == ["offline"]

    async def test_comes_back_through_the_integration_callback(
        self, offline_google, client, signed_in
    ):
        response = await client.get(CONNECT)

        query = parse_qs(urlparse(response.headers["location"]).query)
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

    async def test_refuses_an_unknown_provider(self, offline_google, client, signed_in):
        assert (await client.get("/api/integrations/ZOOM/connect")).status_code == 400

    async def test_refuses_an_unknown_permission(self, offline_google, client, signed_in):
        response = await client.get(CONNECT, params={"permission": "DRIVE"})

        assert response.status_code == 400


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
    async def test_sends_the_tutor_back_to_the_settings_page(
        self, integration_consent_started, google_returns, client, meet_info
    ):
        google_returns(meet_info)

        response = await client.get(CALLBACK)

        assert response.status_code == 302
        assert response.headers["location"] == f"{SETTINGS_PAGE}?connected=GOOGLE"

    async def test_links_google_to_the_password_account(
        self, integration_consent_started, google_returns, client, meet_info
    ):
        google_returns(meet_info)

        await client.get(CALLBACK)

        row = await stored_connection(integration_consent_started["email"])
        assert row.provider_user_id == "108371829371"
        assert MEET_SCOPE in row.scope.split()

    async def test_turns_on_only_what_the_tutor_asked_for(
        self, integration_consent_started, google_returns, client, meet_info
    ):
        calendar = "https://www.googleapis.com/auth/calendar.events"
        google_returns(meet_info.model_copy(update={"scope": f"{meet_info.scope} {calendar}"}))

        await client.get(CALLBACK)

        row = await stored_connection(integration_consent_started["email"])
        assert MEET_SCOPE in row.scope.split()
        assert calendar not in row.scope.split()

    async def test_announces_the_changed_permissions(
        self, integration_consent_started, google_returns, client, meet_info
    ):
        google_returns(meet_info)

        await client.get(CALLBACK)

        assert await announced_events() == ["IntegrationPermissionsChanged"]

    async def test_signs_nobody_in(
        self, integration_consent_started, google_returns, client, meet_info
    ):
        google_returns(meet_info)

        response = await client.get(CALLBACK)

        assert "access_token=" not in response.headers.get("set-cookie", "")
        me = (await client.get("/api/users/me")).json()
        assert me["email"] == integration_consent_started["email"]

    async def test_creates_no_new_user(
        self, integration_consent_started, google_returns, client, meet_info
    ):
        google_returns(meet_info)

        await client.get(CALLBACK)

        async with get_engine().begin() as connection:
            users = (await connection.execute(sa.text('SELECT count(*) FROM "user"'))).scalar_one()
        assert users == 1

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
        await connect_google(integration_consent_started["email"], "another-google-account")
        google_returns(meet_info)

        response = await client.get(CALLBACK)

        assert response.headers["location"] == f"{SETTINGS_PAGE}?error=account_conflict"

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
        assert (await client.get("/api/integrations/ZOOM/callback")).status_code == 400


class TestDisablePermission:
    async def test_answers_204(self, client, store_connection, revoker):
        await store_connection()

        assert (await client.delete(MEET_PERMISSION)).status_code == 204

    async def test_revokes_the_grant_at_google(self, client, store_connection, revoker):
        await store_connection()

        await client.delete(MEET_PERMISSION)

        assert revoker.tokens == ["1//0e-refresh"]

    async def test_announces_the_changed_permissions(self, client, store_connection, revoker):
        await store_connection()

        await client.delete(MEET_PERMISSION)

        assert await announced_events() == ["IntegrationPermissionsChanged"]

    async def test_forgets_the_tokens_but_keeps_the_account_link(
        self, client, store_connection, revoker
    ):
        await store_connection()

        await client.delete(MEET_PERMISSION)

        row = await stored_tokens()
        assert row.provider_user_id == "108371829371"
        assert row.access_token_encrypted is None
        assert row.refresh_token_encrypted is None
        assert row.token_expires_at is None
        assert row.scope is None

    async def test_shows_meet_as_off_afterwards(self, client, store_connection, revoker):
        await store_connection()

        await client.delete(MEET_PERMISSION)

        entry = google((await client.get("/api/integrations")).json())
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

    async def test_requires_authentication(self, client):
        assert (await client.delete(MEET_PERMISSION)).status_code == 401

    async def test_refuses_a_student(self, client, student):
        assert (await client.delete(MEET_PERMISSION)).status_code == 403
