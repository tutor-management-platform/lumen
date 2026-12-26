from datetime import timedelta
from typing import Annotated

from fastapi import APIRouter, Cookie, Request, Response, status

from lumen.core.ratelimit.decorators import limit
from lumen.identity.application.auth import LoginCommand, RefreshTokenCommand, RegisterUserCommand
from lumen.identity.application.password_reset import (
    RequestPasswordResetCommand,
    ResetPasswordCommand,
)
from lumen.identity.application.users import ChangePasswordCommand
from lumen.identity.presentation.dependencies.adapters import CookieManagerDep
from lumen.identity.presentation.dependencies.auth import (
    LoginUserUseCaseDep,
    RefreshTokenUseCaseDep,
    RegisterUserUseCaseDep,
    RequestPasswordResetUseCaseDep,
    ResetPasswordUseCaseDep,
)
from lumen.identity.presentation.dependencies.guards import CurrentUserId
from lumen.identity.presentation.dependencies.users import ChangePasswordUseCaseDep
from lumen.identity.presentation.schemas import (
    ChangePasswordRequest,
    LoginRequest,
    PasswordResetConfirmRequest,
    PasswordResetRequest,
    RegisterRequest,
)
from lumen.identity.presentation.v1 import oauth

router = APIRouter(prefix="/auth", tags=["auth"])
router.include_router(oauth.router)


@router.post("/register", status_code=status.HTTP_201_CREATED)
@limit(requests=10, window=timedelta(hours=1))
async def register(
    request: Request,
    body: RegisterRequest,
    use_case: RegisterUserUseCaseDep,
) -> Response:
    await use_case(RegisterUserCommand(**body.model_dump()))

    return Response(status_code=status.HTTP_201_CREATED)


@router.post("/login", status_code=status.HTTP_204_NO_CONTENT)
@limit(requests=5, window=timedelta(minutes=15))
async def login(
    request: Request,
    body: LoginRequest,
    use_case: LoginUserUseCaseDep,
    cookie_manager: CookieManagerDep,
) -> Response:
    tokens = await use_case(LoginCommand(**body.model_dump()))

    response = Response(status_code=status.HTTP_204_NO_CONTENT)
    cookie_manager.set_auth_cookies(response, tokens)
    return response


@router.post("/refresh", status_code=status.HTTP_204_NO_CONTENT)
@limit(requests=30, window=timedelta(minutes=1))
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
    cookie_manager: CookieManagerDep,
) -> Response:
    tokens = await use_case(user_id, ChangePasswordCommand(**request.model_dump()))

    response = Response(status_code=status.HTTP_204_NO_CONTENT)
    cookie_manager.set_auth_cookies(response, tokens)
    return response


@router.post("/password-reset/request", status_code=status.HTTP_202_ACCEPTED)
@limit(requests=5, window=timedelta(hours=1))
async def request_password_reset(
    request: Request,
    body: PasswordResetRequest,
    use_case: RequestPasswordResetUseCaseDep,
) -> Response:
    await use_case(RequestPasswordResetCommand(**body.model_dump()))
    return Response(status_code=status.HTTP_202_ACCEPTED)


@router.post("/password-reset/confirm", status_code=status.HTTP_204_NO_CONTENT)
@limit(requests=10, window=timedelta(hours=1))
async def confirm_password_reset(
    request: Request,
    body: PasswordResetConfirmRequest,
    use_case: ResetPasswordUseCaseDep,
) -> Response:
    await use_case(ResetPasswordCommand(**body.model_dump()))
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.post("/logout", status_code=status.HTTP_204_NO_CONTENT)
async def logout(cookie_manager: CookieManagerDep) -> Response:
    response = Response(status_code=status.HTTP_204_NO_CONTENT)
    cookie_manager.clear_auth_cookies(response)
    return response
