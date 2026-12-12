from unittest.mock import AsyncMock

import pytest

from lumen.core.errors import ExternalServiceError, InvalidGrantError
from lumen.identity.application.dto.integration import IntegrationPermissionsChanged
from lumen.identity.application.integrations import Integration, IntegrationCatalog
from lumen.identity.application.provider_token import ProviderTokenRevoker
from lumen.identity.application.usecases.integrations import DisableIntegrationPermissionUseCase
from lumen.identity.domain.enums import IntegrationPermission, OAuthProvider

MEET_SCOPE = "https://www.googleapis.com/auth/meetings.space.created"
CALENDAR_SCOPE = "https://www.googleapis.com/auth/calendar.events"
MEET = IntegrationPermission.MEET
GOOGLE = OAuthProvider.GOOGLE


@pytest.fixture
def revoker() -> AsyncMock:
    return AsyncMock(spec=ProviderTokenRevoker)


@pytest.fixture
def use_case(
    uow, oauth_connection_repo, catalog, revoker, outbox
) -> DisableIntegrationPermissionUseCase:
    return DisableIntegrationPermissionUseCase(
        uow, oauth_connection_repo, catalog, {GOOGLE: revoker}, outbox
    )


class TestLastPermission:
    async def test_revokes_the_grant_at_google(self, use_case, connected, revoker, user):
        connected()

        await use_case(user.id, GOOGLE, MEET)

        revoker.revoke_token.assert_awaited_once_with("1//0e-refresh")

    async def test_revokes_with_the_access_token_when_no_refresh_token_is_stored(
        self, use_case, connected, revoker, user
    ):
        connected(refresh_token=None)

        await use_case(user.id, GOOGLE, MEET)

        revoker.revoke_token.assert_awaited_once_with("ya29.access")

    async def test_forgets_the_tokens_and_the_scope(
        self, use_case, connected, oauth_connection_repo, uow, user
    ):
        connection = connected()

        await use_case(user.id, GOOGLE, MEET)

        assert connection.access_token is None
        assert connection.refresh_token is None
        assert connection.token_expires_at is None
        assert connection.scope is None
        oauth_connection_repo.update.assert_awaited_once_with(connection)
        uow.commit.assert_awaited_once()

    async def test_keeps_the_account_link_so_google_sign_in_still_works(
        self, use_case, connected, oauth_connection_repo, user
    ):
        connection = connected()

        await use_case(user.id, GOOGLE, MEET)

        assert connection.provider_user_id == "google-sub-1"
        assert connection.provider_account_email == "ada@gmail.com"
        oauth_connection_repo.update.assert_awaited_once()

    @pytest.mark.parametrize(
        "failure",
        [ExternalServiceError("Google is unreachable"), InvalidGrantError("Token expired")],
        ids=["unreachable", "already-invalid"],
    )
    async def test_forgets_the_tokens_even_when_google_refuses_the_revoke(
        self, use_case, connected, revoker, uow, user, failure
    ):
        connection = connected()
        revoker.revoke_token.side_effect = failure

        await use_case(user.id, GOOGLE, MEET)

        assert connection.refresh_token is None
        uow.commit.assert_awaited_once()

    async def test_logs_a_failed_revoke_without_the_token(
        self, use_case, connected, revoker, user, caplog
    ):
        connected()
        revoker.revoke_token.side_effect = ExternalServiceError("Google answered 503")

        await use_case(user.id, GOOGLE, MEET)

        assert "Could not revoke" in caplog.text
        assert "1//0e-refresh" not in caplog.text
        assert "ya29.access" not in caplog.text


class TestOtherPermissionsStayOn:
    @pytest.fixture
    def catalog(self) -> IntegrationCatalog:
        return IntegrationCatalog(
            [
                Integration(
                    provider=GOOGLE,
                    sign_in_scopes=("openid", "email", "profile"),
                    permissions={MEET: (MEET_SCOPE,), "CALENDAR": (CALENDAR_SCOPE,)},
                )
            ]
        )

    async def test_forgets_only_the_scopes_of_that_permission(
        self, use_case, connected, revoker, user
    ):
        connection = connected(scope=f"openid email profile {MEET_SCOPE} {CALENDAR_SCOPE}")

        await use_case(user.id, GOOGLE, MEET)

        assert connection.scope == f"openid email profile {CALENDAR_SCOPE}"
        assert connection.refresh_token == "1//0e-refresh"
        revoker.revoke_token.assert_not_awaited()


class TestPermissionsChanged:
    async def test_announces_the_disabled_permission(self, use_case, connected, outbox, user):
        connected()

        await use_case(user.id, GOOGLE, MEET)

        outbox.enqueue.assert_awaited_once_with(
            user.id, IntegrationPermissionsChanged(provider=GOOGLE)
        )


class TestNothingToDisable:
    async def test_does_nothing_without_a_connection(
        self, use_case, oauth_connection_repo, revoker, outbox, uow, user
    ):
        await use_case(user.id, GOOGLE, MEET)

        revoker.revoke_token.assert_not_awaited()
        oauth_connection_repo.update.assert_not_awaited()
        outbox.enqueue.assert_not_awaited()
        uow.commit.assert_not_awaited()

    async def test_does_nothing_when_the_permission_is_already_off(
        self, use_case, connected, oauth_connection_repo, revoker, outbox, user
    ):
        connection = connected(scope="openid email profile")

        await use_case(user.id, GOOGLE, MEET)

        assert connection.refresh_token == "1//0e-refresh"
        revoker.revoke_token.assert_not_awaited()
        oauth_connection_repo.update.assert_not_awaited()
        outbox.enqueue.assert_not_awaited()

    async def test_acts_only_on_the_callers_own_connection(
        self, use_case, oauth_connection_repo, user
    ):
        await use_case(user.id, GOOGLE, MEET)

        oauth_connection_repo.get_by_user_id.assert_awaited_once_with(user.id, GOOGLE)
