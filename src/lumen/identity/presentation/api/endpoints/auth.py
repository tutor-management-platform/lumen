from typing import Annotated

from fastapi import APIRouter, Cookie, Depends, Response, status

from lumen.identity.application.dto.auth import (
    LoginCommand,
    RefreshTokenCommand,
    RegisterUserCommand,
)
from lumen.identity.application.dto.user import ChangePasswordCommand
from lumen.identity.application.usecases.auth import (
    LoginUserUseCase,
    RefreshTokenUseCase,
    RegisterUserUseCase,
)
from lumen.identity.application.usecases.users import ChangePasswordUseCase
from lumen.identity.presentation.api.dependencies import (
    CookieManagerDep,
    CurrentUserId,
    get_change_password_use_case,
    get_login_use_case,
    get_refresh_token_use_case,
    get_register_user_use_case,
)
from lumen.identity.presentation.api.endpoints import oauth
from lumen.identity.presentation.api.schemas.auth import (
    ChangePasswordRequest,
    LoginRequest,
    RegisterRequest,
)

router = APIRouter(prefix="/auth", tags=["auth"])
router.include_router(oauth.router)


@router.post("/register", status_code=status.HTTP_201_CREATED)
async def register(
    request: RegisterRequest,
    use_case: Annotated[RegisterUserUseCase, Depends(get_register_user_use_case)],
) -> Response:
    await use_case.execute(RegisterUserCommand(**request.model_dump()))
    return Response(status_code=status.HTTP_201_CREATED)


@router.post("/login", status_code=status.HTTP_204_NO_CONTENT)
async def login(
    request: LoginRequest,
    use_case: Annotated[LoginUserUseCase, Depends(get_login_use_case)],
    cookie_manager: CookieManagerDep,
) -> Response:
    tokens = await use_case.execute(LoginCommand(**request.model_dump()))

    response = Response(status_code=status.HTTP_204_NO_CONTENT)
    cookie_manager.set_auth_cookies(response, tokens)
    return response


@router.post("/refresh", status_code=status.HTTP_204_NO_CONTENT)
async def refresh(
    refresh_token: Annotated[str, Cookie()],
    use_case: Annotated[RefreshTokenUseCase, Depends(get_refresh_token_use_case)],
    cookie_manager: CookieManagerDep,
) -> Response:
    tokens = await use_case.execute(RefreshTokenCommand(refresh_token=refresh_token))

    response = Response(status_code=status.HTTP_204_NO_CONTENT)
    cookie_manager.set_auth_cookies(response, tokens)
    return response


@router.post("/change-password", status_code=status.HTTP_204_NO_CONTENT)
async def change_password(
    request: ChangePasswordRequest,
    user_id: CurrentUserId,
    use_case: Annotated[ChangePasswordUseCase, Depends(get_change_password_use_case)],
) -> Response:
    await use_case.execute(user_id, ChangePasswordCommand(**request.model_dump()))
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.post("/logout", status_code=status.HTTP_204_NO_CONTENT)
async def logout(cookie_manager: CookieManagerDep) -> Response:
    response = Response(status_code=status.HTTP_204_NO_CONTENT)
    cookie_manager.clear_auth_cookies(response)
    return response
