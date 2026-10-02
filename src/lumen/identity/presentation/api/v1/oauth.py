import logging
from urllib.parse import urlencode
from uuid import UUID

from authlib.integrations.base_client import OAuthError
from fastapi import APIRouter, Request, status
from starlette.responses import RedirectResponse

from lumen.identity.domain.exceptions import OAuthAccountConflictError
from lumen.identity.presentation.api.dependencies import (
    CookieManagerDep,
    CurrentTutorId,
    GoogleOAuthClientDep,
    LinkGoogleAccountUseCaseDep,
    OAuthLoginUseCaseDep,
    SettingsDep,
    UowDep,
)
from lumen.shared.domain.ids import UserId

log = logging.getLogger(__name__)

router = APIRouter()

CALLBACK_ROUTE = "google_callback"
LINK_SESSION_KEY = "oauth_link_user_id"


@router.get("/google")
async def google_authorization(
    request: Request, client: GoogleOAuthClientDep, settings: SettingsDep
) -> RedirectResponse:
    request.session.pop(LINK_SESSION_KEY, None)
    redirect_uri = settings.oauth_redirect_uri or str(request.url_for(CALLBACK_ROUTE))
    try:
        return await client.start(request, redirect_uri)
    except Exception as error:
        log.warning("Could not start the Google login", exc_info=True)
        return _failed(settings.oauth_frontend_redirect_url, error)


@router.get("/google/meet")
async def connect_google_meet(
    request: Request,
    tutor_id: CurrentTutorId,
    client: GoogleOAuthClientDep,
    settings: SettingsDep,
) -> RedirectResponse:
    redirect_uri = settings.oauth_redirect_uri or str(request.url_for(CALLBACK_ROUTE))
    try:
        response = await client.start_meet_consent(
            request, redirect_uri, f"{settings.google_scope} {settings.google_meet_scope}"
        )
    except Exception as error:
        log.warning("Could not start the Google Meet connection", exc_info=True)
        return _failed(settings.oauth_meet_redirect_url, error)

    request.session[LINK_SESSION_KEY] = str(tutor_id)
    return response


@router.get("/callback/google", name=CALLBACK_ROUTE)
async def google_callback(
    request: Request,
    client: GoogleOAuthClientDep,
    use_case: OAuthLoginUseCaseDep,
    link_use_case: LinkGoogleAccountUseCaseDep,
    cookie_manager: CookieManagerDep,
    uow: UowDep,
    settings: SettingsDep,
) -> RedirectResponse:
    link_user_id = request.session.pop(LINK_SESSION_KEY, None)
    if link_user_id is not None:
        try:
            await link_use_case(UserId(UUID(link_user_id)), await client.complete(request))
        except Exception as error:
            await uow.rollback()
            log.warning("Google Meet connection failed", exc_info=True)
            return _failed(settings.oauth_meet_redirect_url, error)
        return _redirect(settings.oauth_meet_redirect_url, meet="connected")

    try:
        info = await client.complete(request)
        tokens = await use_case(info)
    except Exception as error:
        await uow.rollback()
        log.warning("Google login failed", exc_info=True)
        return _failed(settings.oauth_frontend_redirect_url, error)

    response = RedirectResponse(
        settings.oauth_frontend_redirect_url, status_code=status.HTTP_302_FOUND
    )
    cookie_manager.set_auth_cookies(response, tokens)
    return response


def _failed(url: str, error: Exception) -> RedirectResponse:
    if isinstance(error, OAuthError) and error.error == "access_denied":
        return _redirect(url, error="cancelled")
    if isinstance(error, OAuthAccountConflictError):
        return _redirect(url, error="account_conflict")
    return _redirect(url, error="oauth_failed")


def _redirect(url: str, **params: str) -> RedirectResponse:
    separator = "&" if "?" in url else "?"
    return RedirectResponse(
        f"{url}{separator}{urlencode(params)}", status_code=status.HTTP_302_FOUND
    )
