import logging
from typing import Annotated
from urllib.parse import urlencode

from fastapi import APIRouter, Depends, Request
from starlette.responses import RedirectResponse

from lumen.identity.application.usecases.auth import OAuthLoginUseCase
from lumen.identity.presentation.api.dependencies import (
    CookieManagerDep,
    GoogleOAuthClientDep,
    SettingsDep,
    get_oauth_login_use_case,
)

log = logging.getLogger(__name__)

router = APIRouter(tags=["auth"])

CALLBACK_ROUTE = "google_callback"
FAILURE_REASON = "oauth_failed"


@router.get("/oauth2/authorization/google")
async def google_authorization(
    request: Request, client: GoogleOAuthClientDep, settings: SettingsDep
) -> RedirectResponse:
    redirect_uri = str(request.url_for(CALLBACK_ROUTE))
    try:
        return await client.start(request, redirect_uri)
    except Exception:
        log.warning("Could not start the Google login", exc_info=True)
        return _failed(settings.oauth_frontend_redirect_url)


@router.get("/login/oauth2/code/google", name=CALLBACK_ROUTE)
async def google_callback(
    request: Request,
    client: GoogleOAuthClientDep,
    use_case: Annotated[OAuthLoginUseCase, Depends(get_oauth_login_use_case)],
    cookie_manager: CookieManagerDep,
    settings: SettingsDep,
) -> RedirectResponse:
    try:
        info = await client.complete(request)
        tokens = await use_case.execute(info)
    except Exception:
        log.warning("Google login failed", exc_info=True)
        return _failed(settings.oauth_frontend_redirect_url)

    response = RedirectResponse(settings.oauth_frontend_redirect_url)
    cookie_manager.set_auth_cookies(response, tokens)
    return response


def _failed(frontend_redirect_url: str) -> RedirectResponse:
    separator = "&" if "?" in frontend_redirect_url else "?"
    return RedirectResponse(
        f"{frontend_redirect_url}{separator}{urlencode({'error': FAILURE_REASON})}"
    )
