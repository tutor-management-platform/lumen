import logging
from datetime import timedelta
from urllib.parse import urlencode

from authlib.integrations.base_client import OAuthError
from fastapi import APIRouter, Request, Response, status
from starlette.responses import RedirectResponse

from lumen.core.deps import UowDep
from lumen.core.ratelimit.decorators import limit
from lumen.identity.application.oauth import OAuthUserInfo
from lumen.identity.application.ports import TokenEncryptor
from lumen.identity.domain.exceptions import OAuthAccountConflictError, RoleRequiredError
from lumen.identity.domain.user import Role
from lumen.identity.presentation.dependencies.adapters import (
    CookieManagerDep,
    GoogleOAuthClientDep,
    SettingsDep,
    TokenEncryptorDep,
)
from lumen.identity.presentation.dependencies.auth import OAuthLoginUseCaseDep
from lumen.identity.presentation.schemas import GoogleSignupRequest, GoogleSignupResponse
from lumen.shared.errors import AuthenticationError

log = logging.getLogger(__name__)

router = APIRouter()

CALLBACK_ROUTE = "google_callback"
SIGNUP_SESSION_KEY = "google_signup"
SIGNUP_ROLE_SESSION_KEY = "google_signup_role"


@router.get("/google", status_code=status.HTTP_302_FOUND, response_class=RedirectResponse)
async def google_authorization(
    request: Request,
    client: GoogleOAuthClientDep,
    settings: SettingsDep,
    role: Role | None = None,
) -> RedirectResponse:
    if role is None:
        request.session.pop(SIGNUP_ROLE_SESSION_KEY, None)
    else:
        request.session[SIGNUP_ROLE_SESSION_KEY] = role.value
    redirect_uri = settings.oauth_redirect_uri or str(request.url_for(CALLBACK_ROUTE))
    try:
        return await client.start(request, redirect_uri)
    except Exception as error:
        log.warning("Could not start the Google login", exc_info=True)
        return failure_redirect(settings.oauth_frontend_redirect_url, error)


@router.get(
    "/callback/google",
    name=CALLBACK_ROUTE,
    status_code=status.HTTP_302_FOUND,
    response_class=RedirectResponse,
)
async def google_callback(
    request: Request,
    client: GoogleOAuthClientDep,
    use_case: OAuthLoginUseCaseDep,
    cookie_manager: CookieManagerDep,
    encryptor: TokenEncryptorDep,
    uow: UowDep,
    settings: SettingsDep,
) -> RedirectResponse:
    role = request.session.pop(SIGNUP_ROLE_SESSION_KEY, None)
    try:
        info = await client.complete(request)
        tokens = await use_case(info, Role(role) if role else None)
    except RoleRequiredError:
        request.session[SIGNUP_SESSION_KEY] = encryptor.encrypt(info.model_dump_json())
        return RedirectResponse(
            settings.oauth_signup_redirect_url, status_code=status.HTTP_302_FOUND
        )
    except Exception as error:
        await uow.rollback()
        log.warning("Google login failed", exc_info=True)
        return failure_redirect(settings.oauth_frontend_redirect_url, error)

    response = RedirectResponse(
        settings.oauth_frontend_redirect_url, status_code=status.HTTP_302_FOUND
    )
    cookie_manager.set_auth_cookies(response, tokens)
    return response


@router.get("/google/signup")
async def google_signup(request: Request, encryptor: TokenEncryptorDep) -> GoogleSignupResponse:
    return GoogleSignupResponse.model_validate(_pending_signup(request, encryptor))


@router.post("/google/signup", status_code=status.HTTP_204_NO_CONTENT)
@limit(requests=10, window=timedelta(hours=1))
async def complete_google_signup(
    request: Request,
    body: GoogleSignupRequest,
    use_case: OAuthLoginUseCaseDep,
    cookie_manager: CookieManagerDep,
    encryptor: TokenEncryptorDep,
) -> Response:
    tokens = await use_case(_pending_signup(request, encryptor), body.role)
    del request.session[SIGNUP_SESSION_KEY]

    response = Response(status_code=status.HTTP_204_NO_CONTENT)
    cookie_manager.set_auth_cookies(response, tokens)
    return response


def _pending_signup(request: Request, encryptor: TokenEncryptor) -> OAuthUserInfo:
    payload = encryptor.decrypt(request.session.get(SIGNUP_SESSION_KEY))
    if payload is None:
        raise AuthenticationError("No Google sign-up is in progress")
    return OAuthUserInfo.model_validate_json(payload)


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
