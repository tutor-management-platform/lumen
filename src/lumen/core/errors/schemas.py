from datetime import UTC, datetime

from pydantic import field_serializer

from lumen.core.schemas.base import BaseSchema


class ErrorResponse(BaseSchema):
    """Error body of the Java backend, kept identical."""

    status: int
    message: str
    timestamp: datetime

    @classmethod
    def of(cls, status: int, message: str) -> "ErrorResponse":
        return cls(status=status, message=message, timestamp=datetime.now(UTC))

    @field_serializer("timestamp")
    def _serialise_timestamp(self, value: datetime) -> str:
        # Jackson rendered Instant with a trailing Z; isoformat would give +00:00.
        return value.astimezone(UTC).isoformat().replace("+00:00", "Z")
