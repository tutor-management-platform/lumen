from typing import Any

from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession

from lumen.identity.domain.entities.tutor_profile import TutorProfile
from lumen.identity.infrastructure.models import TutorProfileModel
from lumen.shared.domain.ids import UserId
from lumen.shared.domain.value_objects import Money

DEFAULT_CURRENCY = "PLN"

_UPDATABLE = ("default_lesson_price", "currency", "updated_at")


def _to_domain(model: TutorProfileModel) -> TutorProfile:
    price = (
        Money(model.default_lesson_price, model.currency)
        if model.default_lesson_price is not None
        else None
    )
    return TutorProfile(
        user_id=model.user_id,
        default_lesson_price=price,
        created_at=model.created_at,
        updated_at=model.updated_at,
    )


def _to_columns(profile: TutorProfile) -> dict[str, Any]:
    price = profile.default_lesson_price
    return {
        "user_id": profile.user_id,
        "default_lesson_price": price.amount if price else None,
        "currency": price.currency if price else DEFAULT_CURRENCY,
        "created_at": profile.created_at,
        "updated_at": profile.updated_at,
    }


class SqlAlchemyTutorProfileRepository:
    def __init__(self, session: AsyncSession) -> None:
        self._session = session

    async def save(self, profile: TutorProfile) -> None:
        statement = insert(TutorProfileModel).values(**_to_columns(profile))
        await self._session.execute(
            statement.on_conflict_do_update(
                index_elements=[TutorProfileModel.user_id],
                set_={column: statement.excluded[column] for column in _UPDATABLE},
            )
        )

    async def find_by_user_id(self, user_id: UserId) -> TutorProfile | None:
        model = await self._session.get(TutorProfileModel, user_id)
        return _to_domain(model) if model else None
