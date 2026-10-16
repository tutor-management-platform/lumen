from decimal import Decimal
from typing import Self

from pydantic import AwareDatetime, ConfigDict, Field, model_validator

from lumen.core.schemas.base import BaseSchema, UtcTimestamp
from lumen.scheduling.application.dto import CreateLessonCommand, UpdateLessonCommand
from lumen.scheduling.domain.entities import Lesson, LessonStatus
from lumen.shared.domain.ids import LessonId, UserId, WorkspaceId
from lumen.shared.domain.value_objects import CurrencyCode, Money, MoneyAmount


class CreateLessonRequest(BaseSchema):
    model_config = ConfigDict(str_strip_whitespace=True)

    workspace_id: WorkspaceId | None = None
    title: str | None = Field(default=None, min_length=1, max_length=255)
    description: str | None = None
    meeting_url: str | None = None
    google_meet_space: str | None = Field(default=None, max_length=255, pattern=r"^spaces/[\w-]+$")
    scheduled_start: AwareDatetime
    duration_minutes: int = Field(gt=0)
    price: MoneyAmount | None = None
    currency: CurrencyCode | None = None

    @model_validator(mode="after")
    def _check_price_is_complete(self) -> Self:
        if (self.price is None) != (self.currency is None):
            raise ValueError("price and currency must be given together")
        return self

    def to_command(self) -> CreateLessonCommand:
        return CreateLessonCommand(
            workspace_id=self.workspace_id,
            title=self.title,
            description=self.description,
            meeting_url=self.meeting_url,
            google_meet_space=self.google_meet_space,
            scheduled_start=self.scheduled_start,
            duration_minutes=self.duration_minutes,
            price=Money.of(self.price, self.currency),
        )


class UpdateLessonRequest(BaseSchema):
    model_config = ConfigDict(str_strip_whitespace=True)

    workspace_id: WorkspaceId | None = None
    title: str | None = Field(default=None, min_length=1, max_length=255)
    description: str | None = None
    meeting_url: str | None = None
    google_meet_space: str | None = Field(default=None, max_length=255, pattern=r"^spaces/[\w-]+$")
    scheduled_start: AwareDatetime | None = None
    duration_minutes: int | None = Field(default=None, gt=0)
    price: MoneyAmount | None = None
    currency: CurrencyCode | None = None

    @model_validator(mode="after")
    def _check_price_is_complete(self) -> Self:
        half_sent = len({"price", "currency"} & self.model_fields_set) == 1
        if half_sent or (self.price is None) != (self.currency is None):
            raise ValueError("price and currency must be given together")
        return self

    def to_command(self) -> UpdateLessonCommand:
        changes = self.model_dump(exclude_unset=True, exclude={"price", "currency"})
        if "price" in self.model_fields_set:
            changes["price"] = Money.of(self.price, self.currency)
        return UpdateLessonCommand(**changes)


class LessonSummaryResponse(BaseSchema):
    id: LessonId
    workspace_id: WorkspaceId | None
    title: str | None
    scheduled_start: UtcTimestamp
    duration_minutes: int
    status: LessonStatus


class LessonResponse(BaseSchema):
    id: LessonId
    tutor_id: UserId
    workspace_id: WorkspaceId | None
    title: str | None
    description: str | None
    meeting_url: str | None
    scheduled_start: UtcTimestamp
    duration_minutes: int
    status: LessonStatus
    price: Decimal | None
    currency: str | None
    created_at: UtcTimestamp
    updated_at: UtcTimestamp

    @classmethod
    def of(cls, lesson: Lesson) -> Self:
        price = lesson.price
        return cls(
            id=lesson.id,
            tutor_id=lesson.tutor_id,
            workspace_id=lesson.workspace_id,
            title=lesson.title,
            description=lesson.description,
            meeting_url=lesson.meeting_url,
            scheduled_start=lesson.scheduled_start,
            duration_minutes=lesson.duration_minutes,
            status=lesson.status,
            price=price.amount if price else None,
            currency=price.currency if price else None,
            created_at=lesson.created_at,
            updated_at=lesson.updated_at,
        )
