from datetime import UTC, datetime

from lumen.core.schemas.base import BaseSchema, UtcTimestamp


class ErrorResponse(BaseSchema):
    status: int
    message: str
    timestamp: UtcTimestamp

    @classmethod
    def of(cls, status: int, message: str) -> "ErrorResponse":
        return cls(status=status, message=message, timestamp=datetime.now(UTC))
