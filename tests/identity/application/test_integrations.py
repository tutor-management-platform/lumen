from datetime import timedelta
from unittest.mock import AsyncMock
from uuid import uuid4

import pytest

from lumen.core.errors import (
    ExternalServiceError,
    InvalidGrantError,
    InvalidInputError,
    ResourceNotFoundError,
)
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
        def test_refuses_a_permission_the_provider_does_not_offer(self):
            bare = Integration(
                provider=OAuthProvider.GOOGLE, sign_in_scopes=("openid",), permissions={}
            )

            with pytest.raises(InvalidInputError):
                bare.scopes_of(IntegrationPermission.MEET)

        def test_asks_for_the_sign_in_scopes_with_every_consent(self, google):
            assert google.consent_scope([IntegrationPermission.MEET]) == (
                f"openid email profile {MEET_SCOPE}"
            )

        def test_asks_for_the_sign_in_scopes_alone_without_permissions(self, google):
            assert google.consent_scope([]) == "openid email profile"

        def test_asks_for_each_scope_once(self, google):
            twice = [IntegrationPermission.MEET, IntegrationPermission.MEET]

            assert google.consent_scope(twice).split().count(MEET_SCOPE) == 1

    class TestEnabled:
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
        def test_finds_an_integration_by_provider(self, google):
            assert IntegrationCatalog([google]).get(OAuthProvider.GOOGLE) is google

        def test_refuses_a_provider_it_does_not_know(self):
            with pytest.raises(ResourceNotFoundError):
                IntegrationCatalog([]).get(OAuthProvider.GOOGLE)

        def test_builds_google_then_zoom_from_the_settings(self, settings):
            """GIVEN the application settings
            WHEN the catalog is built from them
            THEN it holds Google and then Zoom, each with its scopes from the settings"""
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

    async def test_reports_a_connection_with_meet(self, use_case, connected, user):
        connected()

        assert await use_case(user.id) == [google()]

    async def test_reports_a_google_sign_in_without_meet(self, use_case, connected, user):
        connected(scope="openid email profile")

        [status] = await use_case(user.id)

        assert status.connected
        assert status.permissions == [
            PermissionStatus(permission=IntegrationPermission.MEET, enabled=False)
        ]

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
        @pytest.mark.parametrize("linked_before", [False, True], ids=["first", "reconnection"])
        async def test_announces_the_changed_permissions(
            self, use_case, oauth_connection_repo, outbox, user, info, request, linked_before
        ):
            if linked_before:
                request.getfixturevalue("own_connection")

            await use_case(user.id, info, MEET_CONSENT_SCOPE)

            outbox.enqueue.assert_awaited_once_with(
                user.id, IntegrationPermissionsChanged(provider=OAuthProvider.GOOGLE)
            )

    class TestConflicts:
        async def test_refuses_a_google_account_of_another_user(
            self, use_case, own_connection, oauth_connection_repo, outbox, uow, info
        ):
            with pytest.raises(OAuthAccountConflictError):
                await use_case(UserId(uuid4()), info, MEET_CONSENT_SCOPE)

            oauth_connection_repo.update.assert_not_awaited()
            outbox.enqueue.assert_not_awaited()
            uow.commit.assert_not_awaited()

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

        async def test_revokes_with_the_access_token_when_no_refresh_token_is_stored(
            self, use_case, connected, revoker, user
        ):
            connected(refresh_token=None)

            await use_case(user.id, GOOGLE, MEET)

            revoker.revoke_token.assert_awaited_once_with("ya29.access")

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
        async def test_answers_none_without_a_google_connection(self, use_case, user):
            assert await use_case(user.id) is None

        async def test_answers_none_without_the_meet_scope(self, use_case, connected, user):
            connected(scope="openid email profile")

            assert await use_case(user.id) is None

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

        async def test_answers_none_when_an_expired_token_cannot_be_refreshed(
            self, use_case, connected, token_refresher, user
        ):
            connected(token_expires_at=utcnow() - timedelta(minutes=5), refresh_token=None)

            assert await use_case(user.id) is None
            token_refresher.refresh.assert_not_awaited()

    class TestLiveToken:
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

        async def test_lets_a_google_failure_through_without_saving(
            self, use_case, connected, token_refresher, oauth_connection_repo, user
        ):
            connected(token_expires_at=utcnow() - timedelta(minutes=5))
            token_refresher.refresh.side_effect = ExternalServiceError("answered 400")

            with pytest.raises(ExternalServiceError):
                await use_case(user.id)

            oauth_connection_repo.update.assert_not_awaited()

    class TestConcurrentRefresh:
        async def test_locks_the_connection_before_refreshing(
            self, use_case, connected, oauth_connection_repo, user
        ):
            connected(token_expires_at=utcnow() - timedelta(minutes=5))

            await use_case(user.id)

            oauth_connection_repo.get_by_user_id.assert_awaited_with(
                user.id, OAuthProvider.GOOGLE, for_update=True
            )

        async def test_takes_the_token_another_request_refreshed_meanwhile(
            self, use_case, oauth_connection_repo, make_connection, token_refresher, user
        ):
            oauth_connection_repo.get_by_user_id.side_effect = [
                make_connection(token_expires_at=utcnow() - timedelta(minutes=5)),
                make_connection(access_token="refreshed-meanwhile"),
            ]

            assert await use_case(user.id) == "refreshed-meanwhile"
            token_refresher.refresh.assert_not_awaited()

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
