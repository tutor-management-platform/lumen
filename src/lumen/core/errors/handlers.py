import logging
import time
from collections.abc import Awaitable, Callable
from typing import Any
from uuid import UUID

from fastapi import FastAPI, Request, status
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from slowapi.errors import RateLimitExceeded
from sqlalchemy.exc import DBAPIError, IntegrityError
from starlette.exceptions import HTTPException as StarletteHTTPException
from starlette.types import ASGIApp, Message, Receive, Scope, Send

from lumen.core.errors.schemas import ErrorResponse, FieldError, ScheduleConflictItem
from lumen.shared.errors import (
    AccessDeniedError,
    AuthenticationError,
    ExternalServiceError,
    InvalidInputError,
    InvalidStateError,
    ResourceAlreadyExistsError,
    ResourceConflictError,
    ResourceNotFoundError,
    ScheduleConflictError,
    StorageUnavailableError,
)

log = logging.getLogger(__name__)

DATA_EXCEPTION_SQLSTATE_CLASS = "22"
UNIQUE_VIOLATION = "23505"

Handler = Callable[[Request, Exception], Awaitable[JSONResponse]]


def _error_response(
    status_code: int,
    message: str,
    conflicting_id: UUID | None = None,
    errors: list[FieldError] | None = None,
    conflicts: list[ScheduleConflictItem] | None = None,
) -> JSONResponse:
    body = ErrorResponse.of(status_code, message, conflicting_id, errors, conflicts)
    return JSONResponse(
        status_code=status_code,
        content=body.model_dump(mode="json", by_alias=True, exclude_none=True),
    )


def _handler(status_code: int, log_label: str) -> Handler:
    level = logging.WARNING if status_code >= 500 else logging.INFO

    async def handle(request: Request, exc: Exception) -> JSONResponse:
        log.log(level, "%s: %s", log_label, exc)
        return _error_response(status_code, str(exc))

    return handle


def _field_error(error: dict[str, Any]) -> FieldError:
    path = [] if error["type"] == "json_invalid" else error["loc"][1:]
    names = [str(part) for part in path if not _is_union_tag(part)]
    return FieldError(
        field=".".join(names) or None, message=error["msg"].removeprefix("Value error, ")
    )


def _is_union_tag(part: str | int) -> bool:
    return isinstance(part, str) and part.isupper()


async def _handle_validation(request: Request, exc: Exception) -> JSONResponse:
    if not isinstance(exc, RequestValidationError):  # pragma: no cover - registration guard
        raise exc

    errors = [_field_error(error) for error in exc.errors()]
    log.info("Validation error: %s", errors)
    return _error_response(status.HTTP_400_BAD_REQUEST, "Validation failed", errors=errors)


async def _handle_already_exists(request: Request, exc: Exception) -> JSONResponse:
    if not isinstance(exc, ResourceAlreadyExistsError):  # pragma: no cover - registration guard
        raise exc

    log.info("Already exists: %s", exc.resource)
    return _error_response(status.HTTP_409_CONFLICT, str(exc))


async def _handle_conflict(request: Request, exc: Exception) -> JSONResponse:
    if not isinstance(exc, ResourceConflictError):  # pragma: no cover - registration guard
        raise exc

    log.info("Conflict: %s", exc)
    return _error_response(status.HTTP_409_CONFLICT, str(exc), exc.conflicting_id)


async def _handle_schedule_conflict(request: Request, exc: Exception) -> JSONResponse:
    if not isinstance(exc, ScheduleConflictError):  # pragma: no cover - registration guard
        raise exc

    log.info("Conflict: %s", exc)
    conflicts = [ScheduleConflictItem.model_validate(conflict) for conflict in exc.conflicts]
    return _error_response(status.HTTP_409_CONFLICT, str(exc), conflicts=conflicts)


def _postgres_error(exc: Exception) -> tuple[str, str | None]:
    error = getattr(exc, "orig", None)
    sqlstate = getattr(error, "sqlstate", None) or ""
    return sqlstate, getattr(getattr(error, "__cause__", None), "constraint_name", None)


async def _handle_integrity(request: Request, exc: Exception) -> JSONResponse:
    sqlstate, constraint = _postgres_error(exc)
    if sqlstate != UNIQUE_VIOLATION:
        return await _handle_unexpected(request, exc)

    log.info("Data integrity violation: SQLSTATE %s, constraint %s", sqlstate, constraint)
    return _error_response(status.HTTP_409_CONFLICT, "Resource already exists")


async def _handle_dbapi(request: Request, exc: Exception) -> JSONResponse:
    sqlstate, _ = _postgres_error(exc)
    if not sqlstate.startswith(DATA_EXCEPTION_SQLSTATE_CLASS):
        return await _handle_unexpected(request, exc)

    log.warning("Data exception: SQLSTATE %s", sqlstate)
    return _error_response(status.HTTP_400_BAD_REQUEST, "A field value is out of the allowed range")


async def _handle_http_exception(request: Request, exc: Exception) -> JSONResponse:
    if not isinstance(exc, StarletteHTTPException):
        raise exc

    log.info("HTTP error %s: %s", exc.status_code, exc.detail)
    return _error_response(exc.status_code, str(exc.detail))


async def _handle_rate_limit(request: Request, exc: Exception) -> JSONResponse:
    if not isinstance(exc, RateLimitExceeded):  # pragma: no cover - registration guard
        raise exc

    limit, args = request.state.view_rate_limit
    reset, _ = request.app.state.limiter.limiter.get_window_stats(limit, *args)
    retry_after = max(int(reset - time.time()), 1)

    log.warning("Rate limit exceeded for %s", request.url.path)
    response = _error_response(
        status.HTTP_429_TOO_MANY_REQUESTS, f"Too many requests, retry in {retry_after} seconds"
    )
    response.headers["Retry-After"] = str(retry_after)
    return response


async def _handle_unexpected(request: Request, exc: Exception) -> JSONResponse:
    log.exception("Unhandled exception", exc_info=exc)
    return _error_response(status.HTTP_500_INTERNAL_SERVER_ERROR, "Internal server error")


class CatchAllMiddleware:
    def __init__(self, app: ASGIApp) -> None:
        self.app = app

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return

        started = False

        async def send_wrapper(message: Message) -> None:
            nonlocal started
            started = True
            await send(message)

        try:
            await self.app(scope, receive, send_wrapper)
        except Exception as exc:
            if started:
                raise
            response = await _handle_unexpected(Request(scope, receive), exc)
            await response(scope, receive, send)


def register_exception_handlers(app: FastAPI) -> None:
    app.add_middleware(CatchAllMiddleware)

    app.add_exception_handler(RequestValidationError, _handle_validation)
    app.add_exception_handler(StarletteHTTPException, _handle_http_exception)
    app.add_exception_handler(IntegrityError, _handle_integrity)
    app.add_exception_handler(DBAPIError, _handle_dbapi)

    app.add_exception_handler(
        ResourceNotFoundError, _handler(status.HTTP_404_NOT_FOUND, "Not found")
    )
    app.add_exception_handler(ResourceAlreadyExistsError, _handle_already_exists)
    app.add_exception_handler(ResourceConflictError, _handle_conflict)
    app.add_exception_handler(ScheduleConflictError, _handle_schedule_conflict)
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
    app.add_exception_handler(
        StorageUnavailableError,
        _handler(status.HTTP_503_SERVICE_UNAVAILABLE, "Storage unavailable"),
    )
    app.add_exception_handler(
        ExternalServiceError, _handler(status.HTTP_502_BAD_GATEWAY, "Bad gateway")
    )
    app.add_exception_handler(RateLimitExceeded, _handle_rate_limit)

    app.add_exception_handler(Exception, _handle_unexpected)
