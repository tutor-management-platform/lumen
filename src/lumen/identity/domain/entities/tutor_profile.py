from pydantic import ConfigDict

from lumen.shared.domain.ids import UserId
from lumen.shared.domain.mixins import TimestampMixin, utcnow
from lumen.shared.domain.value_objects import Money


class TutorProfile(TimestampMixin):
    model_config = ConfigDict(from_attributes=True)

    user_id: UserId
    default_lesson_price: Money | None = None

    def update_pricing(self, default_lesson_price: Money | None) -> None:
        self.default_lesson_price = default_lesson_price
        self.updated_at = utcnow()

    def __eq__(self, other: object) -> bool:
        if not isinstance(other, TutorProfile):
            return NotImplemented
        return self.user_id == other.user_id

    def __hash__(self) -> int:
        return hash(self.user_id)
