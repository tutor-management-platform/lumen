from datetime import timedelta
from enum import StrEnum
from typing import Any
from uuid import UUID

from pydantic import AwareDatetime, BaseModel, ConfigDict

from lumen.shared.domain.mixins import utcnow

MAX_ATTEMPTS = 8
FIRST_RETRY = timedelta(minutes=1)


class OutboxStatus(StrEnum):
    PENDING = "PENDING"
    PROCESSING = "PROCESSING"
    DONE = "DONE"
    DEAD = "DEAD"


class OutboxMessage(BaseModel):
    model_config = ConfigDict(from_attributes=True, validate_assignment=True)

    id: int
    type: str
    aggregate_id: UUID
    payload: dict[str, Any]
    status: OutboxStatus
    attempts: int
    next_attempt_at: AwareDatetime
    last_error: str | None

    @property
    def is_last_attempt(self) -> bool:
        return self.attempts == MAX_ATTEMPTS - 1

    def fail(self, error: str) -> None:
        self.attempts += 1
        self.last_error = error
        if self.attempts >= MAX_ATTEMPTS:
            self.status = OutboxStatus.DEAD
            return
        self.status = OutboxStatus.PENDING
        self.next_attempt_at = utcnow() + FIRST_RETRY * 2 ** (self.attempts - 1)
