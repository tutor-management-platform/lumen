from typing import Final

from fastapi import Response

from lumen.identity.application.dto.auth import TokenPair

ACCESS_COOKIE: Final = "access_token"
REFRESH_COOKIE: Final = "refresh_token"
ACCESS_COOKIE_PATH: Final = "/"
REFRESH_COOKIE_PATH: Final = "/api/auth"
SAME_SITE: Final = "lax"


class AuthCookieManager:
    def __init__(self, access_token_max_age: int, refresh_token_max_age: int, secure: bool) -> None:
        self.access_token_max_age = access_token_max_age
        self.refresh_token_max_age = refresh_token_max_age
        self.secure = secure

    def set_auth_cookies(self, response: Response, tokens: TokenPair) -> None:
        self._set(
            response,
            ACCESS_COOKIE,
            tokens.access_token,
            ACCESS_COOKIE_PATH,
            self.access_token_max_age,
        )
        self._set(
            response,
            REFRESH_COOKIE,
            tokens.refresh_token,
            REFRESH_COOKIE_PATH,
            self.refresh_token_max_age,
        )

    def clear_auth_cookies(self, response: Response) -> None:
        self._set(response, ACCESS_COOKIE, "", ACCESS_COOKIE_PATH, 0)
        self._set(response, REFRESH_COOKIE, "", REFRESH_COOKIE_PATH, 0)

    def _set(self, response: Response, name: str, value: str, path: str, max_age: int) -> None:
        response.set_cookie(
            key=name,
            value=value,
            max_age=max_age,
            path=path,
            secure=self.secure,
            httponly=True,
            samesite=SAME_SITE,
        )
