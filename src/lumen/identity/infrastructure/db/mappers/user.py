from typing import Any

from lumen.identity.domain.entities import TutorProfile, User
from lumen.identity.infrastructure.db.mappers.base import BaseMapper
from lumen.identity.infrastructure.db.models import TutorProfileModel, UserModel
from lumen.shared.domain.value_objects import Money

DEFAULT_CURRENCY = "PLN"


class UserMapper(BaseMapper[User, UserModel]):
    def __init__(self) -> None:
        super().__init__(User, UserModel)

    def to_columns(self, entity: User) -> dict[str, Any]:
        return super().to_columns(entity) | {
            "role": entity.role.value,
            "timezone": str(entity.timezone),
        }


class TutorProfileMapper(BaseMapper[TutorProfile, TutorProfileModel]):
    def __init__(self) -> None:
        super().__init__(TutorProfile, TutorProfileModel)

    def to_domain(self, model: TutorProfileModel) -> TutorProfile:
        price = (
            Money(amount=model.default_lesson_price, currency=model.currency)
            if model.default_lesson_price is not None
            else None
        )
        return TutorProfile(
            user_id=model.user_id,
            default_lesson_price=price,
            created_at=model.created_at,
            updated_at=model.updated_at,
        )

    def to_columns(self, entity: TutorProfile) -> dict[str, Any]:
        price = entity.default_lesson_price
        return {
            "user_id": entity.user_id,
            "default_lesson_price": price.amount if price else None,
            "currency": price.currency if price else DEFAULT_CURRENCY,
            "created_at": entity.created_at,
            "updated_at": entity.updated_at,
        }


user_mapper = UserMapper()
tutor_profile_mapper = TutorProfileMapper()
