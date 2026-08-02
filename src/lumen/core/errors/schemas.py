from datetime import UTC, datetime

from pydantic import field_serializer

from lumen.core.schemas.base import BaseSchema


class ErrorResponse(BaseSchema):
    status: int
    message: str
    timestamp: datetime

    @classmethod
    def of(cls, status: int, message: str) -> "ErrorResponse":
        return cls(status=status, message=message, timestamp=datetime.now(UTC))

    @field_serializer("timestamp")
    def _serialise_timestamp(self, value: datetime) -> str:
        return value.astimezone(UTC).isoformat().replace("+00:00", "Z")
