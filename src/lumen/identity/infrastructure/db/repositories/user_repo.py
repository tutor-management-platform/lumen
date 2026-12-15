from collections.abc import Sequence
from datetime import datetime

from sqlalchemy import delete, func, insert, select, update
from sqlalchemy.ext.asyncio import AsyncSession

from lumen.identity.domain.entities import User
from lumen.identity.domain.interfaces.repositories import UserRepository
from lumen.identity.infrastructure.db.mappers import user_mapper
from lumen.identity.infrastructure.db.models import UserModel
from lumen.shared.domain.ids import UserId


class SqlAlchemyUserRepository(UserRepository):
    def __init__(self, session: AsyncSession) -> None:
        self.session = session

    async def create(self, user: User) -> None:
        await self.session.execute(insert(UserModel).values(**user_mapper.to_dict(user)))

    async def update(self, user: User) -> None:
        values = user_mapper.to_dict(user)
        await self.session.execute(
            update(UserModel).where(UserModel.id == values.pop("id")).values(**values)
        )

    async def get_by_id(self, user_id: UserId) -> User | None:
        model = await self.session.get(UserModel, user_id)
        return user_mapper.to_domain(model) if model else None

    async def get_for_update(self, user_id: UserId) -> User | None:
        model = (
            await self.session.execute(
                select(UserModel).where(UserModel.id == user_id).with_for_update()
            )
        ).scalar_one_or_none()
        return user_mapper.to_domain(model) if model else None

    async def get_by_email(self, email: str) -> User | None:
        model = (
            await self.session.execute(
                select(UserModel).where(func.lower(UserModel.email) == func.lower(email))
            )
        ).scalar_one_or_none()
        return user_mapper.to_domain(model) if model else None

    async def exists_by_email(self, email: str) -> bool:
        found = (
            await self.session.execute(
                select(UserModel.id).where(func.lower(UserModel.email) == func.lower(email))
            )
        ).scalar_one_or_none()
        return found is not None

    async def get_by_ids(self, user_ids: Sequence[UserId]) -> list[User]:
        if not user_ids:
            return []
        models = (
            (await self.session.execute(select(UserModel).where(UserModel.id.in_(user_ids))))
            .scalars()
            .all()
        )
        return [user_mapper.to_domain(model) for model in models]

    async def delete(self, user_id: UserId) -> None:
        await self.session.execute(delete(UserModel).where(UserModel.id == user_id))

    async def delete_deactivated_before(self, cutoff: datetime) -> list[str | None]:
        deleted = await self.session.execute(
            delete(UserModel)
            .where(UserModel.deactivated_at < cutoff)
            .returning(UserModel.avatar_key)
        )
        return list(deleted.scalars().all())
