import pytest

from lumen.core.errors import InvalidInputError, ResourceNotFoundError
from lumen.identity.application.integrations import Integration, IntegrationCatalog
from lumen.identity.domain.entities import OAuthConnection
from lumen.identity.domain.enums import IntegrationPermission, OAuthProvider

MEET_SCOPE = "https://www.googleapis.com/auth/meetings.space.created"


@pytest.fixture
def google() -> Integration:
    return Integration(
        provider=OAuthProvider.GOOGLE,
        sign_in_scopes=("openid", "email", "profile"),
        permissions={IntegrationPermission.MEET: (MEET_SCOPE,)},
    )


@pytest.fixture
def connection(user) -> OAuthConnection:
    return OAuthConnection(
        user_id=user.id,
        provider=OAuthProvider.GOOGLE,
        provider_user_id="google-sub-1",
        access_token="access",
        scope=f"openid email profile {MEET_SCOPE}",
    )


class TestScopes:
    def test_names_the_scopes_of_a_permission(self, google):
        assert google.scopes_of(IntegrationPermission.MEET) == (MEET_SCOPE,)

    def test_refuses_a_permission_the_provider_does_not_offer(self, user):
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
    def test_a_granted_permission_is_enabled(self, google, connection):
        assert google.is_enabled(connection, IntegrationPermission.MEET)

    def test_a_permission_without_its_scope_is_disabled(self, google, connection):
        connection.drop_scopes([MEET_SCOPE])

        assert not google.is_enabled(connection, IntegrationPermission.MEET)

    def test_nothing_is_enabled_without_a_connection(self, google):
        assert not google.is_enabled(None, IntegrationPermission.MEET)

    def test_lists_the_enabled_permissions(self, google, connection):
        assert google.enabled_permissions(connection) == [IntegrationPermission.MEET]

    def test_lists_nothing_after_the_tokens_are_forgotten(self, google, connection):
        connection.clear_tokens()

        assert google.enabled_permissions(connection) == []


class TestCatalog:
    def test_finds_an_integration_by_provider(self, google):
        assert IntegrationCatalog([google]).get(OAuthProvider.GOOGLE) is google

    def test_refuses_a_provider_it_does_not_know(self):
        with pytest.raises(ResourceNotFoundError):
            IntegrationCatalog([]).get(OAuthProvider.GOOGLE)

    def test_iterates_in_the_order_given(self, google):
        assert list(IntegrationCatalog([google])) == [google]


class TestBuildIntegrationCatalog:
    def test_google_signs_in_with_the_login_scopes(self, settings):
        google = IntegrationCatalog.build_integration_catalog(settings).get(OAuthProvider.GOOGLE)

        assert google.sign_in_scopes == tuple(settings.google_scope.split())

    def test_meet_asks_for_the_configured_scope(self, settings):
        google = IntegrationCatalog.build_integration_catalog(settings).get(OAuthProvider.GOOGLE)

        assert google.scopes_of(IntegrationPermission.MEET) == (settings.google_meet_scope,)

    def test_calendar_asks_for_the_configured_scope(self, settings):
        google = IntegrationCatalog.build_integration_catalog(settings).get(OAuthProvider.GOOGLE)

        assert google.scopes_of(IntegrationPermission.CALENDAR) == (settings.google_calendar_scope,)

    def test_google_offers_meet_and_calendar(self, settings):
        google = IntegrationCatalog.build_integration_catalog(settings).get(OAuthProvider.GOOGLE)

        assert list(google.permissions) == [
            IntegrationPermission.MEET,
            IntegrationPermission.CALENDAR,
        ]

    def test_zoom_reads_the_profile_when_connecting(self, settings):
        zoom = IntegrationCatalog.build_integration_catalog(settings).get(OAuthProvider.ZOOM)

        assert zoom.sign_in_scopes == ("user:read:user",)

    def test_zoom_offers_only_meetings_with_the_configured_scope(self, settings):
        zoom = IntegrationCatalog.build_integration_catalog(settings).get(OAuthProvider.ZOOM)

        assert dict(zoom.permissions) == {
            IntegrationPermission.ZOOM_MEETING: (settings.zoom_meeting_scope,)
        }

    def test_lists_google_before_zoom(self, settings):
        catalog = IntegrationCatalog.build_integration_catalog(settings)

        assert [item.provider for item in catalog] == [OAuthProvider.GOOGLE, OAuthProvider.ZOOM]
