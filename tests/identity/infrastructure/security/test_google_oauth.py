from datetime import UTC, datetime

import pytest
from authlib.integrations.starlette_client import OAuth

from lumen.core.errors import AuthenticationError
from lumen.identity.application.dto.oauth import OAuthUserInfo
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


def test_binds_the_code_to_this_browser_with_pkce(settings):
    oauth = OAuth()
    register_google(oauth, settings)

    assert oauth.create_client("google").client_kwargs["code_challenge_method"] == "S256"


def test_maps_the_google_profile_and_tokens():
    assert to_user_info(CLAIMS, TOKEN) == OAuthUserInfo(
        provider=OAuthProvider.GOOGLE,
        provider_user_id="108371829371",
        email="ada@gmail.com",
        full_name="Ada Lovelace",
        photo_url="https://lh3.googleusercontent.com/ada",
        access_token="ya29.a0-access",
        refresh_token="1//0e-refresh",
        token_expires_at=datetime.fromtimestamp(1785000000, UTC),
        scope="openid email profile",
    )


def test_survives_a_profile_without_a_name_or_picture_and_a_repeat_consent():
    info = to_user_info(
        {"sub": "1", "email": "ada@gmail.com", "email_verified": True},
        {"access_token": "ya29.a0-access"},
    )

    assert (info.full_name, info.photo_url, info.refresh_token, info.token_expires_at) == (
        None,
        None,
        None,
        None,
    )


@pytest.mark.parametrize(
    ("claims", "message"),
    [
        (CLAIMS | {"email_verified": False}, "not verified"),
        ({key: value for key, value in CLAIMS.items() if key != "email_verified"}, "not verified"),
        ({key: value for key, value in CLAIMS.items() if key != "sub"}, "required profile"),
        ({key: value for key, value in CLAIMS.items() if key != "email"}, "required profile"),
    ],
    ids=["unverified", "no-verified-flag", "no-subject", "no-email"],
)
def test_refuses_an_incomplete_profile(claims, message):
    with pytest.raises(AuthenticationError, match=message):
        to_user_info(claims, TOKEN)
