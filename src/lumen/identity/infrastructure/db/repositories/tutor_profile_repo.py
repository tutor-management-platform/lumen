from sqlalchemy import insert, update
from sqlalchemy.ext.asyncio import AsyncSession

from lumen.identity.domain.entities import TutorProfile
from lumen.identity.domain.interfaces.repositories import TutorProfileRepository
from lumen.identity.infrastructure.db.mappers import tutor_profile_mapper
from lumen.identity.infrastructure.db.models import TutorProfileModel
from lumen.shared.domain.ids import UserId


class SqlAlchemyTutorProfileRepository(TutorProfileRepository):
    def __init__(self, session: AsyncSession) -> None:
        self.session = session

    async def create(self, profile: TutorProfile) -> None:
        await self.session.execute(
            insert(TutorProfileModel).values(**tutor_profile_mapper.to_dict(profile))
        )

    async def update(self, profile: TutorProfile) -> None:
        values = tutor_profile_mapper.to_dict(profile)
        await self.session.execute(
            update(TutorProfileModel)
            .where(TutorProfileModel.user_id == values.pop("user_id"))
            .values(**values)
        )

    async def get_by_user_id(self, user_id: UserId) -> TutorProfile | None:
        model = await self.session.get(TutorProfileModel, user_id)
        return tutor_profile_mapper.to_domain(model) if model else None
