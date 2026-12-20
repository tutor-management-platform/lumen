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
        [("granted", [IntegrationPermission.MEET]), ("scope-dropped", []), ("no-connection", [])],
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
        catalog = IntegrationCatalog.build_integration_catalog(settings)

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
                permissions={IntegrationPermission.ZOOM_MEETING: (settings.zoom_meeting_scope,)},
            ),
        ]
        assert list(catalog.get(OAuthProvider.GOOGLE).permissions) == [
            IntegrationPermission.MEET,
            IntegrationPermission.CALENDAR,
        ]
