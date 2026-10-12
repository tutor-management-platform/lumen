import logging
from urllib.parse import urlencode

from authlib.integrations.base_client import OAuthError
from fastapi import APIRouter, Request, status
from starlette.responses import RedirectResponse

from lumen.identity.domain.exceptions import OAuthAccountConflictError
from lumen.identity.presentation.api.dependencies import (
    CookieManagerDep,
    GoogleOAuthClientDep,
    OAuthLoginUseCaseDep,
    SettingsDep,
    UowDep,
)

log = logging.getLogger(__name__)

router = APIRouter()

CALLBACK_ROUTE = "google_callback"


@router.get("/google")
async def google_authorization(
    request: Request, client: GoogleOAuthClientDep, settings: SettingsDep
) -> RedirectResponse:
    redirect_uri = settings.oauth_redirect_uri or str(request.url_for(CALLBACK_ROUTE))
    try:
        return await client.start(request, redirect_uri)
    except Exception as error:
        log.warning("Could not start the Google login", exc_info=True)
        return failure_redirect(settings.oauth_frontend_redirect_url, error)


@router.get("/callback/google", name=CALLBACK_ROUTE)
async def google_callback(
    request: Request,
    client: GoogleOAuthClientDep,
    use_case: OAuthLoginUseCaseDep,
    cookie_manager: CookieManagerDep,
    uow: UowDep,
    settings: SettingsDep,
) -> RedirectResponse:
    try:
        info = await client.complete(request)
        tokens = await use_case(info)
    except Exception as error:
        await uow.rollback()
        log.warning("Google login failed", exc_info=True)
        return failure_redirect(settings.oauth_frontend_redirect_url, error)

    response = RedirectResponse(
        settings.oauth_frontend_redirect_url, status_code=status.HTTP_302_FOUND
    )
    cookie_manager.set_auth_cookies(response, tokens)
    return response


def failure_redirect(url: str, error: Exception) -> RedirectResponse:
    if isinstance(error, OAuthError) and error.error == "access_denied":
        return redirect_to(url, error="cancelled")
    if isinstance(error, OAuthAccountConflictError):
        return redirect_to(url, error="account_conflict")
    return redirect_to(url, error="oauth_failed")


def redirect_to(url: str, **params: str) -> RedirectResponse:
    separator = "&" if "?" in url else "?"
    return RedirectResponse(
        f"{url}{separator}{urlencode(params)}", status_code=status.HTTP_302_FOUND
    )
