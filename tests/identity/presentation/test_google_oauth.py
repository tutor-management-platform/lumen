from datetime import UTC, datetime

import pytest
from authlib.integrations.starlette_client import OAuth

from lumen.identity.application.oauth import OAuthUserInfo
from lumen.identity.domain.oauth import OAuthProvider
from lumen.identity.presentation.google_oauth import register_google, to_user_info
from lumen.shared.errors import AuthenticationError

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


# GIVEN the settings of the application
# WHEN Google is registered as a sign-in provider
# THEN the consent is protected with PKCE
def test_binds_the_code_to_this_browser_with_pkce(settings):
    oauth = OAuth()
    register_google(oauth, settings)

    assert oauth.create_client("google").client_kwargs["code_challenge_method"] == "S256"


# GIVEN a full Google profile and a set of tokens
# WHEN they are turned into the data of the user
# THEN every field is filled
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


# GIVEN a Google profile without a name and a photo, and an answer with only an access token
# WHEN they are turned into the data of the user
# THEN the missing fields are empty, and no error is raised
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


# GIVEN a Google profile without a verified address, an id or an address
# WHEN it is turned into the data of the user
# THEN the sign-in is refused with the reason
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
