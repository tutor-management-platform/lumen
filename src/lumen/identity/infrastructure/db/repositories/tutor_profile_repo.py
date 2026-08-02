from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession

from lumen.identity.domain.entities import TutorProfile
from lumen.identity.domain.interfaces.repositories import ITutorProfileRepository
from lumen.identity.infrastructure.db.mappers import tutor_profile_mapper
from lumen.identity.infrastructure.db.models import TutorProfileModel
from lumen.shared.domain.ids import UserId

UPDATABLE = ("default_lesson_price", "currency", "updated_at")


class SqlAlchemyTutorProfileRepository(ITutorProfileRepository):
    def __init__(self, session: AsyncSession) -> None:
        self.session = session

    async def save(self, profile: TutorProfile) -> None:
        statement = insert(TutorProfileModel).values(**tutor_profile_mapper.to_columns(profile))
        await self.session.execute(
            statement.on_conflict_do_update(
                index_elements=[TutorProfileModel.user_id],
                set_={column: statement.excluded[column] for column in UPDATABLE},
            )
        )

    async def get_by_user_id(self, user_id: UserId) -> TutorProfile | None:
        model = await self.session.get(TutorProfileModel, user_id)
        return tutor_profile_mapper.to_domain(model) if model else None
