from datetime import UTC, datetime

import pytest
from authlib.integrations.starlette_client import OAuth

from lumen.core.errors import AuthenticationError
from lumen.identity.domain.enums import OAuthProvider
from lumen.identity.infrastructure.security import register_google
from lumen.identity.infrastructure.security.google_oauth import to_user_info

CLAIMS = {
    "sub": "108371829371",
    "email": "ada@gmail.com",
    "email_verified": True,
    "name": "Ada Lovelace",
    "picture": "https://lh3.googleusercontent.com/ada",
}

TOKEN = {
    "access_token": "ya29.a0-access",
    "refresh_token": "1//0e-refresh",
    "expires_at": 1785000000,
    "scope": "openid email profile",
}


class TestRegistration:
    @pytest.fixture
    def client(self, settings):
        oauth = OAuth()
        register_google(oauth, settings)
        return oauth.create_client("google")

    def test_asks_google_for_the_scopes_the_profile_needs(self, client):
        assert client.client_kwargs["scope"] == "openid email profile"

    def test_binds_the_code_to_this_browser_with_pkce(self, client):
        assert client.client_kwargs["code_challenge_method"] == "S256"


class TestProfile:
    def test_reads_the_google_subject_as_the_provider_id(self):
        assert to_user_info(CLAIMS, TOKEN).provider_user_id == "108371829371"

    def test_names_google_as_the_provider(self):
        assert to_user_info(CLAIMS, TOKEN).provider is OAuthProvider.GOOGLE

    def test_reads_the_profile_fields(self):
        info = to_user_info(CLAIMS, TOKEN)

        assert info.email == "ada@gmail.com"
        assert info.full_name == "Ada Lovelace"
        assert info.photo_url == "https://lh3.googleusercontent.com/ada"

    def test_survives_a_profile_without_a_name_or_picture(self):
        info = to_user_info({"sub": "1", "email": "ada@gmail.com", "email_verified": True}, TOKEN)

        assert info.full_name is None
        assert info.photo_url is None


class TestTokens:
    def test_carries_the_tokens(self):
        info = to_user_info(CLAIMS, TOKEN)

        assert info.access_token == "ya29.a0-access"
        assert info.refresh_token == "1//0e-refresh"
        assert info.scope == "openid email profile"

    def test_reads_the_expiry_as_an_aware_instant(self):
        expiry = to_user_info(CLAIMS, TOKEN).token_expires_at

        assert expiry == datetime.fromtimestamp(1785000000, UTC)
        assert expiry.tzinfo is not None

    def test_survives_a_repeat_consent_without_a_refresh_token(self):
        info = to_user_info(CLAIMS, {"access_token": "ya29.a0-access"})

        assert info.refresh_token is None
        assert info.token_expires_at is None


class TestRejections:
    def test_refuses_an_email_google_has_not_verified(self):
        with pytest.raises(AuthenticationError, match="not verified"):
            to_user_info(CLAIMS | {"email_verified": False}, TOKEN)

    def test_refuses_a_profile_that_omits_the_verified_flag(self):
        claims = {key: value for key, value in CLAIMS.items() if key != "email_verified"}

        with pytest.raises(AuthenticationError, match="not verified"):
            to_user_info(claims, TOKEN)

    def test_refuses_a_profile_without_a_subject(self):
        claims = {key: value for key, value in CLAIMS.items() if key != "sub"}

        with pytest.raises(AuthenticationError, match="required profile attributes"):
            to_user_info(claims, TOKEN)

    def test_refuses_a_profile_without_an_email(self):
        claims = {key: value for key, value in CLAIMS.items() if key != "email"}

        with pytest.raises(AuthenticationError, match="required profile attributes"):
            to_user_info(claims, TOKEN)
