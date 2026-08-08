import logging
from typing import Annotated
from urllib.parse import urlencode

from authlib.integrations.base_client import OAuthError
from fastapi import APIRouter, Depends, Request
from starlette.responses import RedirectResponse

from lumen.core.config import Settings
from lumen.identity.application.usecases.auth import OAuthLoginUseCase
from lumen.identity.presentation.api.dependencies import (
    CookieManagerDep,
    GoogleOAuthClientDep,
    SessionDep,
    SettingsDep,
    get_oauth_login_use_case,
)

log = logging.getLogger(__name__)

router = APIRouter(tags=["auth"])

CALLBACK_ROUTE = "google_callback"
FAILURE_REASON = "oauth_failed"
CANCELLED_REASON = "cancelled"
ACCESS_DENIED = "access_denied"


@router.get("/google")
async def google_authorization(
    request: Request, client: GoogleOAuthClientDep, settings: SettingsDep
) -> RedirectResponse:
    redirect_uri = settings.oauth_redirect_uri or str(request.url_for(CALLBACK_ROUTE))
    try:
        return await client.start(request, redirect_uri)
    except Exception as error:
        log.warning("Could not start the Google login", exc_info=True)
        return _failed(settings, error)


@router.get("/callback/google", name=CALLBACK_ROUTE)
async def google_callback(
    request: Request,
    client: GoogleOAuthClientDep,
    use_case: Annotated[OAuthLoginUseCase, Depends(get_oauth_login_use_case)],
    cookie_manager: CookieManagerDep,
    session: SessionDep,
    settings: SettingsDep,
) -> RedirectResponse:
    try:
        info = await client.complete(request)
        tokens = await use_case.execute(info)
    except Exception as error:
        await session.rollback()
        log.warning("Google login failed", exc_info=True)
        return _failed(settings, error)

    response = RedirectResponse(settings.oauth_frontend_redirect_url)
    cookie_manager.set_auth_cookies(response, tokens)
    return response


def _failed(settings: Settings, error: Exception) -> RedirectResponse:
    declined = isinstance(error, OAuthError) and error.error == ACCESS_DENIED
    reason = CANCELLED_REASON if declined else FAILURE_REASON

    url = settings.oauth_frontend_redirect_url
    separator = "&" if "?" in url else "?"
    return RedirectResponse(f"{url}{separator}{urlencode({'error': reason})}")
