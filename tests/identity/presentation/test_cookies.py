import pytest
from fastapi import Response

from lumen.identity.application.auth import TokenPair
from lumen.identity.presentation.cookies import AuthCookieManager


@pytest.fixture
def tokens() -> TokenPair:
    return TokenPair(access_token="access-token", refresh_token="refresh-token")


@pytest.fixture
def cookies() -> AuthCookieManager:
    return AuthCookieManager(access_token_max_age=900, refresh_token_max_age=604800, secure=False)


def written(response: Response) -> dict[str, dict[str, str]]:
    jar = {}
    for name, header in response.raw_headers:
        if name.decode().lower() != "set-cookie":
            continue
        parts = [part.strip() for part in header.decode().split(";")]
        cookie, _, value = parts[0].partition("=")
        attributes = {"value": value}
        for part in parts[1:]:
            key, _, attribute = part.partition("=")
            attributes[key.lower()] = attribute
        jar[cookie] = attributes
    return jar


# GIVEN an access token and a refresh token
# WHEN they are written to the response
# THEN both are HTTP-only cookies with their own lifetime and path
def test_writes_both_tokens_as_http_only_lax_cookies_on_their_paths(cookies, tokens):
    response = Response()

    cookies.set_auth_cookies(response, tokens)

    assert written(response) == {
        "access_token": {
            "value": "access-token",
            "httponly": "",
            "max-age": "900",
            "path": "/",
            "samesite": "lax",
        },
        "refresh_token": {
            "value": "refresh-token",
            "httponly": "",
            "max-age": "604800",
            "path": "/api/v1/auth",
            "samesite": "lax",
        },
    }


# GIVEN the "secure" setting turned on or off
# WHEN the tokens are written to the response
# THEN the cookies are marked as secure only when it is on
@pytest.mark.parametrize("secure", [True, False], ids=["https", "plain-http"])
def test_marks_the_cookies_secure_only_when_configured(tokens, secure):
    response = Response()

    AuthCookieManager(900, 604800, secure=secure).set_auth_cookies(response, tokens)

    assert ["secure" in attributes for attributes in written(response).values()] == [secure] * 2


# GIVEN a response
# WHEN the cookies of the tokens are cleared
# THEN both are emptied on the same paths where they were written
def test_clears_both_tokens_on_the_paths_it_wrote(cookies):
    response = Response()

    cookies.clear_auth_cookies(response)

    assert {
        name: (attributes["value"], attributes["max-age"], attributes["path"])
        for name, attributes in written(response).items()
    } == {"access_token": ('""', "0", "/"), "refresh_token": ('""', "0", "/api/v1/auth")}
