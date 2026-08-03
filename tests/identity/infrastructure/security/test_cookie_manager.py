import pytest
from fastapi import Response

from lumen.identity.application.dto.auth import TokenPair
from lumen.identity.infrastructure.security import AuthCookieManager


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


class TestSetAuthCookies:
    def test_writes_both_tokens(self, cookies, tokens):
        response = Response()

        cookies.set_auth_cookies(response, tokens)

        jar = written(response)
        assert jar["access_token"]["value"] == "access-token"
        assert jar["refresh_token"]["value"] == "refresh-token"

    def test_confines_the_refresh_token_to_the_auth_routes(self, cookies, tokens):
        response = Response()

        cookies.set_auth_cookies(response, tokens)

        jar = written(response)
        assert jar["access_token"]["path"] == "/"
        assert jar["refresh_token"]["path"] == "/api/auth"

    def test_keeps_the_cookies_out_of_javascript(self, cookies, tokens):
        response = Response()

        cookies.set_auth_cookies(response, tokens)

        for attributes in written(response).values():
            assert "httponly" in attributes
            assert attributes["samesite"] == "lax"

    def test_carries_the_configured_lifetimes(self, cookies, tokens):
        response = Response()

        cookies.set_auth_cookies(response, tokens)

        jar = written(response)
        assert jar["access_token"]["max-age"] == "900"
        assert jar["refresh_token"]["max-age"] == "604800"

    def test_marks_the_cookies_secure_when_configured(self, tokens):
        response = Response()

        AuthCookieManager(900, 604800, secure=True).set_auth_cookies(response, tokens)

        for attributes in written(response).values():
            assert "secure" in attributes

    def test_leaves_the_cookies_insecure_over_plain_http(self, cookies, tokens):
        response = Response()

        cookies.set_auth_cookies(response, tokens)

        for attributes in written(response).values():
            assert "secure" not in attributes


class TestClearAuthCookies:
    def test_expires_both_tokens(self, cookies):
        response = Response()

        cookies.clear_auth_cookies(response)

        for attributes in written(response).values():
            assert attributes["max-age"] == "0"
            assert attributes["value"] == '""'

    def test_clears_on_the_paths_it_wrote(self, cookies):
        response = Response()

        cookies.clear_auth_cookies(response)

        jar = written(response)
        assert jar["access_token"]["path"] == "/"
        assert jar["refresh_token"]["path"] == "/api/auth"
