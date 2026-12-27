from datetime import UTC, datetime
from uuid import UUID

from lumen.core.schemas.base import BaseSchema, UtcTimestamp


class FieldError(BaseSchema):
    field: str | None = None
    message: str


class ScheduleConflictItem(BaseSchema):
    scheduled_start: UtcTimestamp
    conflicting_id: UUID


class ErrorResponse(BaseSchema):
    status: int
    message: str
    timestamp: UtcTimestamp
    conflicting_id: UUID | None = None
    errors: list[FieldError] | None = None
    conflicts: list[ScheduleConflictItem] | None = None

    @classmethod
    def of(
        cls,
        status: int,
        message: str,
        conflicting_id: UUID | None = None,
        errors: list[FieldError] | None = None,
        conflicts: list[ScheduleConflictItem] | None = None,
    ) -> "ErrorResponse":
        return cls(
            status=status,
            message=message,
            timestamp=datetime.now(UTC),
            conflicting_id=conflicting_id,
            errors=errors,
            conflicts=conflicts,
        )
