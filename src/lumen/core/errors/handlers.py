import logging
from collections.abc import Awaitable, Callable

from fastapi import FastAPI, Request, status
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from sqlalchemy.exc import IntegrityError
from starlette.exceptions import HTTPException as StarletteHTTPException

from lumen.core.errors.exceptions import (
    AccessDeniedError,
    AuthenticationError,
    InvalidInputError,
    InvalidStateError,
    ResourceAlreadyExistsError,
    ResourceNotFoundError,
)
from lumen.core.errors.schemas import ErrorResponse

log = logging.getLogger(__name__)

Handler = Callable[[Request, Exception], Awaitable[JSONResponse]]


def _error_response(status_code: int, message: str) -> JSONResponse:
    body = ErrorResponse.of(status_code, message)
    return JSONResponse(status_code=status_code, content=body.model_dump(by_alias=True))


def _handler(status_code: int, log_label: str) -> Handler:

    async def handle(request: Request, exc: Exception) -> JSONResponse:
        log.warning("%s: %s", log_label, exc)
        return _error_response(status_code, str(exc))

    return handle


async def _handle_validation(request: Request, exc: Exception) -> JSONResponse:
    if not isinstance(exc, RequestValidationError):  # pragma: no cover - registration guard
        raise exc

    message = ", ".join(
        f"{'.'.join(str(part) for part in error['loc'][1:])}: {error['msg']}"
        for error in exc.errors()
    )
    log.warning("Validation error: %s", message)
    return _error_response(status.HTTP_400_BAD_REQUEST, message)


async def _handle_integrity(request: Request, exc: Exception) -> JSONResponse:
    log.warning("Data integrity violation: %s", exc)
    return _error_response(
        status.HTTP_409_CONFLICT, "Resource already exists or violates a constraint"
    )


async def _handle_http_exception(request: Request, exc: Exception) -> JSONResponse:
    if not isinstance(exc, StarletteHTTPException):
        raise exc

    log.warning("HTTP error %s: %s", exc.status_code, exc.detail)
    return _error_response(exc.status_code, str(exc.detail))


async def _handle_unexpected(request: Request, exc: Exception) -> JSONResponse:
    log.exception("Unhandled exception", exc_info=exc)
    return _error_response(status.HTTP_500_INTERNAL_SERVER_ERROR, "Internal server error")


def register_exception_handlers(app: FastAPI) -> None:

    app.add_exception_handler(RequestValidationError, _handle_validation)
    app.add_exception_handler(StarletteHTTPException, _handle_http_exception)
    app.add_exception_handler(IntegrityError, _handle_integrity)

    app.add_exception_handler(
        ResourceNotFoundError, _handler(status.HTTP_404_NOT_FOUND, "Not found")
    )
    app.add_exception_handler(
        ResourceAlreadyExistsError, _handler(status.HTTP_409_CONFLICT, "Already exists")
    )
    app.add_exception_handler(
        InvalidInputError, _handler(status.HTTP_400_BAD_REQUEST, "Bad request")
    )
    app.add_exception_handler(InvalidStateError, _handler(status.HTTP_409_CONFLICT, "Conflict"))
    app.add_exception_handler(
        AuthenticationError, _handler(status.HTTP_401_UNAUTHORIZED, "Unauthenticated")
    )
    app.add_exception_handler(
        AccessDeniedError, _handler(status.HTTP_403_FORBIDDEN, "Access denied")
    )
    app.add_exception_handler(ValueError, _handler(status.HTTP_400_BAD_REQUEST, "Bad request"))

    app.add_exception_handler(Exception, _handle_unexpected)
