from datetime import timedelta
from unittest.mock import AsyncMock
from uuid import uuid4

import pytest

from lumen.core.outbox import Outbox
from lumen.identity.application.integrations import (
    DisableIntegrationPermissionUseCase,
    GetProviderAccessTokenUseCase,
    Integration,
    IntegrationCatalog,
    IntegrationStatus,
    LinkProviderAccountUseCase,
    ListIntegrationsUseCase,
    PermissionStatus,
)
from lumen.identity.application.oauth import IntegrationPermissionsChanged, OAuthUserInfo
from lumen.identity.application.ports import (
    ProviderAccessToken,
    ProviderTokenRefresher,
    ProviderTokenRevoker,
)
from lumen.identity.domain.exceptions import OAuthAccountConflictError
from lumen.identity.domain.oauth import IntegrationPermission, OAuthConnection, OAuthProvider
from lumen.shared.domain.ids import UserId
from lumen.shared.domain.mixins import utcnow
from lumen.shared.errors import (
    ExternalServiceError,
    InvalidGrantError,
    InvalidInputError,
    ResourceNotFoundError,
)

MEET_SCOPE = "https://www.googleapis.com/auth/meetings.space.created"
CALENDAR_SCOPE = "https://www.googleapis.com/auth/calendar.events"
MEET_CONSENT_SCOPE = f"openid email profile {MEET_SCOPE}"
MEET = IntegrationPermission.MEET
GOOGLE = OAuthProvider.GOOGLE


@pytest.fixture
def catalog() -> IntegrationCatalog:
    return IntegrationCatalog(
        [
            Integration(
                provider=OAuthProvider.GOOGLE,
                sign_in_scopes=("openid", "email", "profile"),
                permissions={IntegrationPermission.MEET: (MEET_SCOPE,)},
            )
        ]
    )


@pytest.fixture
def outbox() -> AsyncMock:
    return AsyncMock(spec=Outbox)


@pytest.fixture
def connected(oauth_connection_repo, user):
    def store(**overrides) -> OAuthConnection:
        defaults = {
            "user_id": user.id,
            "provider": OAuthProvider.GOOGLE,
            "provider_user_id": "google-sub-1",
            "provider_account_email": "ada@gmail.com",
            "access_token": "ya29.access",
            "refresh_token": "1//0e-refresh",
            "scope": f"openid email profile {MEET_SCOPE}",
        }
        connection = OAuthConnection(**(defaults | overrides))
        oauth_connection_repo.get_by_user_id.return_value = connection
        return connection

    return store


class TestIntegrationCatalog:
    @pytest.fixture
    def google(self) -> Integration:
        return Integration(
            provider=OAuthProvider.GOOGLE,
            sign_in_scopes=("openid", "email", "profile"),
            permissions={IntegrationPermission.MEET: (MEET_SCOPE,)},
        )

    @pytest.fixture
    def connection(self, user) -> OAuthConnection:
        return OAuthConnection(
            user_id=user.id,
            provider=OAuthProvider.GOOGLE,
            provider_user_id="google-sub-1",
            access_token="access",
            scope=f"openid email profile {MEET_SCOPE}",
        )

    class TestScopes:
        # GIVEN a provider that offers no permissions
        # WHEN the scopes of a permission are requested
        # THEN the permission is refused
        def test_refuses_a_permission_the_provider_does_not_offer(self):
            bare = Integration(
                provider=OAuthProvider.GOOGLE, sign_in_scopes=("openid",), permissions={}
            )

            with pytest.raises(InvalidInputError):
                bare.scopes_of(IntegrationPermission.MEET)

        # GIVEN a provider with sign-in scopes and a Meet permission
        # WHEN the scope of a consent for Meet is built
        # THEN it has the sign-in scopes and the Meet scope
        def test_asks_for_the_sign_in_scopes_with_every_consent(self, google):
            assert google.consent_scope([IntegrationPermission.MEET]) == (
                f"openid email profile {MEET_SCOPE}"
            )

        # GIVEN a provider with sign-in scopes
        # WHEN the scope of a consent without permissions is built
        # THEN it has only the sign-in scopes
        def test_asks_for_the_sign_in_scopes_alone_without_permissions(self, google):
            assert google.consent_scope([]) == "openid email profile"

        # GIVEN the same permission requested twice
        # WHEN the scope of a consent is built
        # THEN the Meet scope is in it once
        def test_asks_for_each_scope_once(self, google):
            twice = [IntegrationPermission.MEET, IntegrationPermission.MEET]

            assert google.consent_scope(twice).split().count(MEET_SCOPE) == 1

    class TestEnabled:
        # GIVEN a connection with the Meet scope, one without it, or no connection
        # WHEN the enabled permissions are listed
        # THEN Meet is enabled only when its scope is granted
        @pytest.mark.parametrize(
            ("state", "enabled"),
            [
                ("granted", [IntegrationPermission.MEET]),
                ("scope-dropped", []),
                ("no-connection", []),
            ],
            ids=["granted", "scope-dropped", "no-connection"],
        )
        def test_lists_the_permissions_whose_scopes_are_granted(
            self, google, connection, state, enabled
        ):
            if state == "scope-dropped":
                connection.drop_scopes([MEET_SCOPE])

            assert google.enabled_permissions(None if state == "no-connection" else connection) == (
                enabled
            )

    class TestCatalog:
        # GIVEN a catalog with Google
        # WHEN Google is looked up
        # THEN its integration is returned
        def test_finds_an_integration_by_provider(self, google):
            assert IntegrationCatalog([google]).get(OAuthProvider.GOOGLE) is google

        # GIVEN an empty catalog
        # WHEN Google is looked up
        # THEN the provider is reported as not found
        def test_refuses_a_provider_it_does_not_know(self):
            with pytest.raises(ResourceNotFoundError):
                IntegrationCatalog([]).get(OAuthProvider.GOOGLE)

        # GIVEN the application settings
        # WHEN the catalog is built from them
        # THEN it holds Google and then Zoom, each with its scopes from the settings
        def test_builds_google_then_zoom_from_the_settings(self, settings):
            catalog = IntegrationCatalog.build(settings)

            assert list(catalog) == [
                Integration(
                    provider=OAuthProvider.GOOGLE,
                    sign_in_scopes=tuple(settings.google_scope.split()),
                    permissions={
                        IntegrationPermission.MEET: (settings.google_meet_scope,),
                        IntegrationPermission.CALENDAR: (settings.google_calendar_scope,),
                    },
                ),
                Integration(
                    provider=OAuthProvider.ZOOM,
                    sign_in_scopes=("user:read:user",),
                    permissions={
                        IntegrationPermission.ZOOM_MEETING: (settings.zoom_meeting_scope,)
                    },
                ),
            ]
            assert list(catalog.get(OAuthProvider.GOOGLE).permissions) == [
                IntegrationPermission.MEET,
                IntegrationPermission.CALENDAR,
            ]


def google(**overrides) -> IntegrationStatus:
    defaults = {
        "provider": OAuthProvider.GOOGLE,
        "connected": True,
        "account_email": "ada@gmail.com",
        "permissions": [PermissionStatus(permission=IntegrationPermission.MEET, enabled=True)],
    }
    return IntegrationStatus(**(defaults | overrides))


class TestListIntegrations:
    @pytest.fixture
    def use_case(self, oauth_connection_repo, catalog) -> ListIntegrationsUseCase:
        return ListIntegrationsUseCase(oauth_connection_repo, catalog)

    # GIVEN a user without connections
    # WHEN the integrations are listed
    # THEN Google is listed as not connected, with the Meet permission turned off
    async def test_lists_every_provider_of_the_catalog_even_unconnected(self, use_case, user):
        assert await use_case(user.id) == [
            google(
                connected=False,
                account_email=None,
                permissions=[
                    PermissionStatus(permission=IntegrationPermission.MEET, enabled=False)
                ],
            )
        ]

    # GIVEN a user with Google and Meet connected
    # WHEN the integrations are listed
    # THEN Google is connected, and Meet is turned on
    async def test_reports_a_connection_with_meet(self, use_case, connected, user):
        connected()

        assert await use_case(user.id) == [google()]

    # GIVEN a user who only signs in with Google
    # WHEN the integrations are listed
    # THEN Google is connected, and Meet is turned off
    async def test_reports_a_google_sign_in_without_meet(self, use_case, connected, user):
        connected(scope="openid email profile")

        [status] = await use_case(user.id)

        assert status.connected
        assert status.permissions == [
            PermissionStatus(permission=IntegrationPermission.MEET, enabled=False)
        ]

    # GIVEN a connection whose tokens were forgotten
    # WHEN the integrations are listed
    # THEN the account is still connected, and Meet is turned off
    async def test_keeps_the_account_linked_after_the_tokens_were_forgotten(
        self, use_case, connected, user
    ):
        connected().clear_tokens()

        [status] = await use_case(user.id)

        assert status.connected
        assert status.account_email == "ada@gmail.com"
        assert not status.permissions[0].enabled


class TestLinkProviderAccount:
    @pytest.fixture
    def info(self) -> OAuthUserInfo:
        return OAuthUserInfo(
            provider=OAuthProvider.GOOGLE,
            provider_user_id="google-sub-1",
            email="ada.work@gmail.com",
            access_token="meet-access",
            refresh_token="meet-refresh",
            token_expires_at=utcnow() + timedelta(hours=1),
            scope=MEET_CONSENT_SCOPE,
        )

    @pytest.fixture
    def use_case(self, uow, oauth_connection_repo, outbox) -> LinkProviderAccountUseCase:
        return LinkProviderAccountUseCase(uow, oauth_connection_repo, outbox)

    @pytest.fixture
    def own_connection(self, oauth_connection_repo, user) -> OAuthConnection:
        connection = OAuthConnection(
            user_id=user.id,
            provider=OAuthProvider.GOOGLE,
            provider_user_id="google-sub-1",
            access_token="login-access",
            refresh_token="first-consent-refresh",
            scope="openid email profile",
        )
        oauth_connection_repo.get_by_provider_user_id.return_value = connection
        return connection

    class TestFirstConnection:
        # GIVEN a user without a connection, and Google granting more scopes than requested
        # WHEN the account is linked
        # THEN the connection is stored with only the requested scopes
        async def test_links_the_account_with_only_the_requested_scopes_google_granted(
            self, use_case, oauth_connection_repo, uow, user, info
        ):
            await use_case(
                user.id,
                info.model_copy(update={"scope": f"{MEET_CONSENT_SCOPE} {CALENDAR_SCOPE}"}),
                MEET_CONSENT_SCOPE,
            )

            created = oauth_connection_repo.create.await_args.args[0]
            assert (
                created.user_id,
                created.provider_user_id,
                created.provider_account_email,
                created.refresh_token,
                created.scope,
            ) == (user.id, "google-sub-1", "ada.work@gmail.com", "meet-refresh", MEET_CONSENT_SCOPE)
            uow.commit.assert_awaited_once()

    class TestReconnection:
        # GIVEN a connection of the user with the calendar scope
        # WHEN the user gives access to Meet with the same account
        # THEN the connection has the new token and both scopes, and no second one is created
        async def test_merges_the_new_grant_into_the_stored_scopes(
            self, use_case, own_connection, oauth_connection_repo, uow, user, info
        ):
            own_connection.scope = f"openid email profile {CALENDAR_SCOPE}"

            await use_case(
                user.id,
                info.model_copy(update={"scope": f"{MEET_CONSENT_SCOPE} {CALENDAR_SCOPE}"}),
                MEET_CONSENT_SCOPE,
            )

            oauth_connection_repo.update.assert_awaited_once_with(own_connection)
            oauth_connection_repo.create.assert_not_awaited()
            assert own_connection.access_token == "meet-access"
            assert own_connection.scope == f"openid email profile {CALENDAR_SCOPE} {MEET_SCOPE}"
            uow.commit.assert_awaited_once()

    class TestPermissionsChanged:
        # GIVEN a user who links Google for the first time or again
        # WHEN the account is linked
        # THEN a message about the changed permissions is in the outbox
        @pytest.mark.parametrize("linked_before", [False, True], ids=["first", "reconnection"])
        async def test_announces_the_changed_permissions(
            self, use_case, oauth_connection_repo, outbox, user, info, request, linked_before
        ):
            if linked_before:
                request.getfixturevalue("own_connection")

            await use_case(user.id, info, MEET_CONSENT_SCOPE)

            [stored] = (
                oauth_connection_repo.update if linked_before else oauth_connection_repo.create
            ).await_args.args
            outbox.enqueue.assert_awaited_once_with(
                stored.id,
                IntegrationPermissionsChanged(user_id=user.id, provider=OAuthProvider.GOOGLE),
            )

    class TestConflicts:
        # GIVEN a Google account linked to one user
        # WHEN another user links it
        # THEN the request is refused, and nothing is stored or queued
        async def test_refuses_a_google_account_of_another_user(
            self, use_case, own_connection, oauth_connection_repo, outbox, uow, info
        ):
            with pytest.raises(OAuthAccountConflictError):
                await use_case(UserId(uuid4()), info, MEET_CONSENT_SCOPE)

            oauth_connection_repo.update.assert_not_awaited()
            outbox.enqueue.assert_not_awaited()
            uow.commit.assert_not_awaited()

        # GIVEN a user with one Google account linked
        # WHEN the user links another Google account
        # THEN the request is refused, and nothing is stored
        async def test_refuses_a_second_google_account(
            self, use_case, oauth_connection_repo, uow, user, info
        ):
            oauth_connection_repo.get_by_user_id.return_value = OAuthConnection(
                user_id=user.id, provider=OAuthProvider.GOOGLE, provider_user_id="google-sub-2"
            )

            with pytest.raises(OAuthAccountConflictError):
                await use_case(user.id, info, MEET_CONSENT_SCOPE)

            oauth_connection_repo.create.assert_not_awaited()
            uow.commit.assert_not_awaited()


class TestDisableIntegrationPermission:
    @pytest.fixture
    def revoker(self) -> AsyncMock:
        return AsyncMock(spec=ProviderTokenRevoker)

    @pytest.fixture
    def use_case(
        self, uow, oauth_connection_repo, catalog, revoker, outbox
    ) -> DisableIntegrationPermissionUseCase:
        return DisableIntegrationPermissionUseCase(
            uow, oauth_connection_repo, catalog, {GOOGLE: revoker}, outbox
        )

    class TestLastPermission:
        # GIVEN a connection whose only permission is Meet
        # WHEN the user turns Meet off
        # THEN the token is revoked and forgotten, and the account stays linked
        async def test_revokes_and_forgets_the_grant_but_keeps_the_account_link(
            self, use_case, connected, revoker, oauth_connection_repo, uow, user
        ):
            connection = connected()

            await use_case(user.id, GOOGLE, MEET)

            revoker.revoke_token.assert_awaited_once_with("1//0e-refresh")
            assert (
                connection.access_token,
                connection.refresh_token,
                connection.token_expires_at,
                connection.scope,
                connection.provider_user_id,
                connection.provider_account_email,
            ) == (None, None, None, None, "google-sub-1", "ada@gmail.com")
            oauth_connection_repo.update.assert_awaited_once_with(connection)
            uow.commit.assert_awaited_once()

        # GIVEN a connection without a refresh token
        # WHEN the user turns Meet off
        # THEN the access token is revoked instead
        async def test_revokes_with_the_access_token_when_no_refresh_token_is_stored(
            self, use_case, connected, revoker, user
        ):
            connected(refresh_token=None)

            await use_case(user.id, GOOGLE, MEET)

            revoker.revoke_token.assert_awaited_once_with("ya29.access")

        # GIVEN Google that is unavailable or no longer accepts the token
        # WHEN the user turns Meet off
        # THEN the tokens are forgotten all the same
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

        # GIVEN Google failing to revoke the token
        # WHEN the user turns Meet off
        # THEN the failure is in the log, and the tokens are not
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

        # GIVEN a connection with the Meet and the calendar permissions
        # WHEN the user turns Meet off
        # THEN only the Meet scope is dropped, and the token is not revoked
        async def test_forgets_only_the_scopes_of_that_permission(
            self, use_case, connected, revoker, user
        ):
            connection = connected(scope=f"openid email profile {MEET_SCOPE} {CALENDAR_SCOPE}")

            await use_case(user.id, GOOGLE, MEET)

            assert connection.scope == f"openid email profile {CALENDAR_SCOPE}"
            assert connection.refresh_token == "1//0e-refresh"
            revoker.revoke_token.assert_not_awaited()

    class TestPermissionsChanged:
        # GIVEN a connection with the Meet permission
        # WHEN the user turns Meet off
        # THEN a message about the changed permissions is in the outbox
        async def test_announces_the_disabled_permission(self, use_case, connected, outbox, user):
            connection = connected()

            await use_case(user.id, GOOGLE, MEET)

            outbox.enqueue.assert_awaited_once_with(
                connection.id, IntegrationPermissionsChanged(user_id=user.id, provider=GOOGLE)
            )

    class TestNothingToDisable:
        # GIVEN a user without a connection
        # WHEN the user turns Meet off
        # THEN nothing is revoked, stored or queued
        async def test_does_nothing_without_a_connection(
            self, use_case, oauth_connection_repo, revoker, outbox, uow, user
        ):
            await use_case(user.id, GOOGLE, MEET)

            revoker.revoke_token.assert_not_awaited()
            oauth_connection_repo.update.assert_not_awaited()
            outbox.enqueue.assert_not_awaited()
            uow.commit.assert_not_awaited()

        # GIVEN a connection without the Meet permission
        # WHEN the user turns Meet off
        # THEN the token stays, and nothing is revoked, stored or queued
        async def test_does_nothing_when_the_permission_is_already_off(
            self, use_case, connected, oauth_connection_repo, revoker, outbox, uow, user
        ):
            connection = connected(scope="openid email profile")

            await use_case(user.id, GOOGLE, MEET)

            assert connection.refresh_token == "1//0e-refresh"
            revoker.revoke_token.assert_not_awaited()
            oauth_connection_repo.update.assert_not_awaited()
            outbox.enqueue.assert_not_awaited()
            uow.commit.assert_not_awaited()


class TestGetProviderAccessToken:
    @pytest.fixture
    def refreshed(self) -> ProviderAccessToken:
        return ProviderAccessToken(
            access_token="fresh-access",
            expires_at=utcnow() + timedelta(hours=1),
            scope=MEET_CONSENT_SCOPE,
        )

    @pytest.fixture
    def token_refresher(self, refreshed) -> AsyncMock:
        refresher = AsyncMock(spec=ProviderTokenRefresher)
        refresher.refresh.return_value = refreshed
        return refresher

    @pytest.fixture
    def make_connection(self, user):
        def build(**overrides) -> OAuthConnection:
            defaults = {
                "user_id": user.id,
                "provider": OAuthProvider.GOOGLE,
                "provider_user_id": "google-sub-1",
                "access_token": "live-access",
                "refresh_token": "stored-refresh",
                "token_expires_at": utcnow() + timedelta(hours=1),
                "scope": MEET_CONSENT_SCOPE,
            }
            return OAuthConnection(**(defaults | overrides))

        return build

    @pytest.fixture
    def connected(self, oauth_connection_repo, make_connection):
        def store(**overrides) -> OAuthConnection:
            connection = make_connection(**overrides)
            oauth_connection_repo.get_by_user_id.return_value = connection
            return connection

        return store

    @pytest.fixture
    def use_case(self, oauth_connection_repo, token_refresher) -> GetProviderAccessTokenUseCase:
        return GetProviderAccessTokenUseCase(
            oauth_connection_repo, token_refresher, OAuthProvider.GOOGLE, (MEET_SCOPE,)
        )

    class TestWithoutMeetAccess:
        # GIVEN a user without a connection
        # WHEN the access token is requested
        # THEN there is no token
        async def test_answers_none_without_a_google_connection(self, use_case, user):
            assert await use_case(user.id) is None

        # GIVEN a connection without the Meet scope
        # WHEN the access token is requested
        # THEN there is no token
        async def test_answers_none_without_the_meet_scope(self, use_case, connected, user):
            connected(scope="openid email profile")

            assert await use_case(user.id) is None

        # GIVEN a connection that has only some of the required scopes
        # WHEN the access token is requested
        # THEN there is no token
        async def test_answers_none_without_every_required_scope(
            self, oauth_connection_repo, token_refresher, connected, user
        ):
            connected()
            use_case = GetProviderAccessTokenUseCase(
                oauth_connection_repo,
                token_refresher,
                OAuthProvider.GOOGLE,
                (MEET_SCOPE, "openid", "calendar"),
            )

            assert await use_case(user.id) is None

        # GIVEN an expired access token and no refresh token
        # WHEN the access token is requested
        # THEN there is no token, and Google is not called
        async def test_answers_none_when_an_expired_token_cannot_be_refreshed(
            self, use_case, connected, token_refresher, user
        ):
            connected(token_expires_at=utcnow() - timedelta(minutes=5), refresh_token=None)

            assert await use_case(user.id) is None
            token_refresher.refresh.assert_not_awaited()

    class TestLiveToken:
        # GIVEN a connection with a valid access token
        # WHEN the access token is requested
        # THEN the stored token is returned without a lock, a refresh or an update
        async def test_returns_the_stored_token_without_locking_or_calling_google(
            self, use_case, connected, token_refresher, oauth_connection_repo, user
        ):
            connected()

            assert await use_case(user.id) == "live-access"
            oauth_connection_repo.get_by_user_id.assert_awaited_once_with(
                user.id, OAuthProvider.GOOGLE
            )
            token_refresher.refresh.assert_not_awaited()
            oauth_connection_repo.update.assert_not_awaited()

    class TestRefresh:
        # GIVEN a token that has expired, is about to expire or has no known expiry
        # WHEN the access token is requested
        # THEN the token is refreshed, and the new one is returned
        @pytest.mark.parametrize(
            "expires_in",
            [timedelta(minutes=-5), timedelta(seconds=30), None],
            ids=["expired", "expiring-within-a-minute", "no-recorded-expiry"],
        )
        async def test_refreshes_a_token_that_is_about_to_expire(
            self, use_case, connected, token_refresher, user, expires_in
        ):
            connected(token_expires_at=None if expires_in is None else utcnow() + expires_in)

            assert await use_case(user.id) == "fresh-access"
            token_refresher.refresh.assert_awaited_once_with("stored-refresh")

        # GIVEN an expired token, and Google answering with a new refresh token and fewer scopes
        # WHEN the access token is requested
        # THEN the new tokens, the expiry and the scopes are stored
        async def test_saves_the_refreshed_token(
            self, use_case, connected, token_refresher, oauth_connection_repo, user, refreshed
        ):
            connection = connected(token_expires_at=utcnow() - timedelta(minutes=5))
            token_refresher.refresh.return_value = refreshed.model_copy(
                update={"refresh_token": "rotated-refresh", "scope": f"openid {MEET_SCOPE}"}
            )

            await use_case(user.id)

            oauth_connection_repo.update.assert_awaited_once_with(connection)
            assert (
                connection.access_token,
                connection.refresh_token,
                connection.token_expires_at,
                connection.scope,
            ) == ("fresh-access", "rotated-refresh", refreshed.expires_at, f"openid {MEET_SCOPE}")

        # GIVEN an expired token and Google failing to refresh it
        # WHEN the access token is requested
        # THEN the error is passed on, and nothing is stored
        async def test_lets_a_google_failure_through_without_saving(
            self, use_case, connected, token_refresher, oauth_connection_repo, user
        ):
            connected(token_expires_at=utcnow() - timedelta(minutes=5))
            token_refresher.refresh.side_effect = ExternalServiceError("answered 400")

            with pytest.raises(ExternalServiceError):
                await use_case(user.id)

            oauth_connection_repo.update.assert_not_awaited()

    class TestConcurrentRefresh:
        # GIVEN a connection with an expired token
        # WHEN the access token is requested
        # THEN the connection is read again with a lock before the refresh
        async def test_locks_the_connection_before_refreshing(
            self, use_case, connected, oauth_connection_repo, user
        ):
            connected(token_expires_at=utcnow() - timedelta(minutes=5))

            await use_case(user.id)

            oauth_connection_repo.get_by_user_id.assert_awaited_with(
                user.id, OAuthProvider.GOOGLE, for_update=True
            )

        # GIVEN an expired token that another request refreshes before the lock is taken
        # WHEN the access token is requested
        # THEN the token of the other request is returned without a second refresh
        async def test_takes_the_token_another_request_refreshed_meanwhile(
            self, use_case, oauth_connection_repo, make_connection, token_refresher, user
        ):
            oauth_connection_repo.get_by_user_id.side_effect = [
                make_connection(token_expires_at=utcnow() - timedelta(minutes=5)),
                make_connection(access_token="refreshed-meanwhile"),
            ]

            assert await use_case(user.id) == "refreshed-meanwhile"
            token_refresher.refresh.assert_not_awaited()

        # GIVEN a connection that disappears before the lock is taken
        # WHEN the access token is requested
        # THEN there is no token, and nothing is refreshed
        async def test_answers_none_when_the_grant_vanished_meanwhile(
            self, use_case, oauth_connection_repo, make_connection, token_refresher, user
        ):
            oauth_connection_repo.get_by_user_id.side_effect = [
                make_connection(token_expires_at=utcnow() - timedelta(minutes=5)),
                None,
            ]

            assert await use_case(user.id) is None
            token_refresher.refresh.assert_not_awaited()

    class TestOtherProvider:
        # GIVEN a user with a Zoom connection
        # WHEN the access token of Zoom is requested
        # THEN the connection of Zoom is read, and its token is returned
        async def test_reads_the_connection_of_its_own_provider(
            self, oauth_connection_repo, token_refresher, make_connection, user
        ):
            oauth_connection_repo.get_by_user_id.return_value = make_connection(
                provider=OAuthProvider.ZOOM, scope="user:read:user meeting:write:meeting"
            )
            use_case = GetProviderAccessTokenUseCase(
                oauth_connection_repo,
                token_refresher,
                OAuthProvider.ZOOM,
                ("meeting:write:meeting",),
            )

            assert await use_case(user.id) == "live-access"
            oauth_connection_repo.get_by_user_id.assert_awaited_once_with(
                user.id, OAuthProvider.ZOOM
            )

    class TestRevokedGrant:
        # GIVEN an expired token whose access was taken back in Google
        # WHEN the access token is requested
        # THEN there is no token, the tokens are forgotten, and the account stays linked
        async def test_forgets_a_revoked_grant_but_keeps_the_account_link(
            self, use_case, connected, token_refresher, oauth_connection_repo, user
        ):
            token_refresher.refresh.side_effect = InvalidGrantError("Token has been revoked.")
            revoked = connected(token_expires_at=utcnow() - timedelta(minutes=5))

            assert await use_case(user.id) is None
            oauth_connection_repo.update.assert_awaited_once_with(revoked)
            assert (
                revoked.access_token,
                revoked.refresh_token,
                revoked.token_expires_at,
                revoked.scope,
                revoked.provider_user_id,
            ) == (None, None, None, None, "google-sub-1")
