from dataclasses import dataclass, field
from datetime import UTC, datetime

from lumen.shared.domain.ids import UserId
from lumen.shared.domain.value_objects import Money


def _now() -> datetime:
    return datetime.now(UTC)


@dataclass(slots=True, eq=False)
class TutorProfile:
    user_id: UserId
    default_lesson_price: Money | None = None
    created_at: datetime = field(default_factory=_now)
    updated_at: datetime = field(default_factory=_now)

    @classmethod
    def create(cls, user_id: UserId) -> "TutorProfile":
        now = _now()
        return cls(user_id=user_id, created_at=now, updated_at=now)

    def update_pricing(self, default_lesson_price: Money | None) -> None:
        self.default_lesson_price = default_lesson_price
        self.updated_at = _now()

    def __eq__(self, other: object) -> bool:
        if not isinstance(other, TutorProfile):
            return NotImplemented
        return self.user_id == other.user_id

    def __hash__(self) -> int:
        return hash(self.user_id)
