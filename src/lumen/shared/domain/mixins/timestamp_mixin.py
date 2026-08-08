from datetime import UTC, datetime

from pydantic import AwareDatetime, BaseModel, Field


def utcnow() -> AwareDatetime:
    return datetime.now(UTC)


class TimestampMixin(BaseModel):
    created_at: AwareDatetime = Field(default_factory=utcnow)
    updated_at: AwareDatetime = Field(default_factory=utcnow)
