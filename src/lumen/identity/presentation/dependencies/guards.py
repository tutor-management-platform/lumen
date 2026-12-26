from typing import Annotated

from fastapi import Cookie, Depends, Header, Request

from lumen.core.config import get_settings
from lumen.core.ratelimit.deps import get_client_ip
from lumen.identity.application.ports import AccessClaims
from lumen.identity.domain.user import Role
from lumen.identity.presentation.dependencies.adapters import TokenServiceDep, get_token_service
from lumen.shared.domain.ids import UserId
from lumen.shared.errors import AccessDeniedError, AuthenticationError

BEARER_PREFIX = "Bearer "


def get_access_token(
    authorization: Annotated[str | None, Header()] = None,
    access_token: Annotated[str | None, Cookie()] = None,
) -> str:
    if authorization and authorization.startswith(BEARER_PREFIX):
        return authorization.removeprefix(BEARER_PREFIX)
    if access_token:
        return access_token
    raise AuthenticationError("Authentication required")


def get_current_claims(
    token: Annotated[str, Depends(get_access_token)], token_service: TokenServiceDep
) -> AccessClaims:
    return token_service.decode_access_token(token)


CurrentClaims = Annotated[AccessClaims, Depends(get_current_claims)]


def get_current_user_id(claims: CurrentClaims) -> UserId:
    return claims.user_id


def get_current_tutor_id(claims: CurrentClaims) -> UserId:
    if claims.role is not Role.TUTOR:
        raise AccessDeniedError("Tutor role required")
    return claims.user_id


def get_current_student_id(claims: CurrentClaims) -> UserId:
    if claims.role is not Role.STUDENT:
        raise AccessDeniedError("Student role required")
    return claims.user_id


def user_rate_limit_key(request: Request) -> str:
    try:
        token = get_access_token(
            request.headers.get("authorization"), request.cookies.get("access_token")
        )
        claims = get_token_service(get_settings()).decode_access_token(token)
    except AuthenticationError:
        return get_client_ip(request)
    return f"user:{claims.user_id}"


CurrentUserId = Annotated[UserId, Depends(get_current_user_id)]
CurrentTutorId = Annotated[UserId, Depends(get_current_tutor_id)]
CurrentStudentId = Annotated[UserId, Depends(get_current_student_id)]
