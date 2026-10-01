from typing import Annotated

from fastapi import APIRouter, Cookie, Request, Response, status

from lumen.core.errors import AuthenticationError
from lumen.core.ratelimit import limiter as throttle
from lumen.core.ratelimit.deps import ClientIpDep, RateLimiterDep
from lumen.identity.application.dto.auth import (
    LoginCommand,
    RefreshTokenCommand,
    RegisterUserCommand,
)
from lumen.identity.application.dto.user import ChangePasswordCommand
from lumen.identity.presentation.api.dependencies import (
    ChangePasswordUseCaseDep,
    CookieManagerDep,
    CurrentUserId,
    LoginRateLimitDep,
    LoginUseCaseDep,
    RefreshTokenUseCaseDep,
    RegisterUserUseCaseDep,
    refresh_rate,
    registration_rate,
)
from lumen.identity.presentation.api.schemas.auth import (
    ChangePasswordRequest,
    LoginRequest,
    RegisterRequest,
)
from lumen.identity.presentation.api.v1 import oauth

router = APIRouter(prefix="/auth", tags=["auth"])
router.include_router(oauth.router)


@router.post("/register", status_code=status.HTTP_201_CREATED)
@throttle.limit(registration_rate)
async def register(
    request: Request,
    body: RegisterRequest,
    use_case: RegisterUserUseCaseDep,
) -> Response:
    await use_case(RegisterUserCommand(**body.model_dump()))

    return Response(status_code=status.HTTP_201_CREATED)


@router.post("/login", status_code=status.HTTP_204_NO_CONTENT)
async def login(
    request: LoginRequest,
    use_case: LoginUseCaseDep,
    cookie_manager: CookieManagerDep,
    limiter: RateLimiterDep,
    rule: LoginRateLimitDep,
    client_ip: ClientIpDep,
) -> Response:
    key = f"login:{client_ip}:{request.email}"
    await limiter.check(key, rule)
    try:
        tokens = await use_case(LoginCommand(**request.model_dump()))
    except AuthenticationError:
        await limiter.hit(key, rule)
        raise
    await limiter.reset(key)

    response = Response(status_code=status.HTTP_204_NO_CONTENT)
    cookie_manager.set_auth_cookies(response, tokens)
    return response


@router.post("/refresh", status_code=status.HTTP_204_NO_CONTENT)
@throttle.limit(refresh_rate)
async def refresh(
    request: Request,
    refresh_token: Annotated[str, Cookie()],
    use_case: RefreshTokenUseCaseDep,
    cookie_manager: CookieManagerDep,
) -> Response:
    tokens = await use_case(RefreshTokenCommand(refresh_token=refresh_token))

    response = Response(status_code=status.HTTP_204_NO_CONTENT)
    cookie_manager.set_auth_cookies(response, tokens)
    return response


@router.post("/change-password", status_code=status.HTTP_204_NO_CONTENT)
async def change_password(
    request: ChangePasswordRequest,
    user_id: CurrentUserId,
    use_case: ChangePasswordUseCaseDep,
) -> Response:
    await use_case(user_id, ChangePasswordCommand(**request.model_dump()))
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.post("/logout", status_code=status.HTTP_204_NO_CONTENT)
async def logout(cookie_manager: CookieManagerDep) -> Response:
    response = Response(status_code=status.HTTP_204_NO_CONTENT)
    cookie_manager.clear_auth_cookies(response)
    return response
