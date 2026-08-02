from collections.abc import Sequence
from datetime import datetime

from sqlalchemy import delete, select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession

from lumen.identity.domain.entities import User
from lumen.identity.domain.interfaces.repositories import IUserRepository
from lumen.identity.infrastructure.db.mappers import user_mapper
from lumen.identity.infrastructure.db.models import UserModel
from lumen.shared.domain.ids import UserId

UPDATABLE = (
    "email",
    "password_hash",
    "full_name",
    "phone",
    "avatar_url",
    "bio",
    "role",
    "timezone",
    "locale",
    "last_login_at",
    "deactivated_at",
    "token_version",
    "updated_at",
)


class SqlAlchemyUserRepository(IUserRepository):
    def __init__(self, session: AsyncSession) -> None:
        self.session = session

    async def save(self, user: User) -> None:
        statement = insert(UserModel).values(**user_mapper.to_columns(user))
        await self.session.execute(
            statement.on_conflict_do_update(
                index_elements=[UserModel.id],
                set_={column: statement.excluded[column] for column in UPDATABLE},
            )
        )

    async def get_by_id(self, user_id: UserId) -> User | None:
        model = await self.session.get(UserModel, user_id)
        return user_mapper.to_domain(model) if model else None

    async def get_by_email(self, email: str) -> User | None:
        model = (
            await self.session.execute(select(UserModel).where(UserModel.email == email))
        ).scalar_one_or_none()
        return user_mapper.to_domain(model) if model else None

    async def exists_by_email(self, email: str) -> bool:
        found = (
            await self.session.execute(select(UserModel.id).where(UserModel.email == email))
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

    async def delete_deactivated_before(self, cutoff: datetime) -> int:
        deleted = await self.session.execute(
            delete(UserModel).where(UserModel.deactivated_at < cutoff).returning(UserModel.id)
        )
        return len(deleted.scalars().all())
