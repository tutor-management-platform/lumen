from collections.abc import Sequence
from datetime import datetime
from typing import Any
from zoneinfo import ZoneInfo

from sqlalchemy import delete, select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession

from lumen.identity.domain.entities.user import User
from lumen.identity.domain.role import Role
from lumen.identity.infrastructure.models import UserModel
from lumen.shared.domain.ids import UserId
from lumen.shared.domain.value_objects import LocaleCode, PhoneNumber

_UPDATABLE = (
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


def _to_domain(model: UserModel) -> User:
    return User(
        id=model.id,
        email=model.email,
        password_hash=model.password_hash,
        full_name=model.full_name,
        role=Role(model.role),
        timezone=ZoneInfo(model.timezone),
        locale=LocaleCode(model.locale),
        phone=PhoneNumber(model.phone) if model.phone else None,
        avatar_url=model.avatar_url,
        bio=model.bio,
        deactivated_at=model.deactivated_at,
        last_login_at=model.last_login_at,
        token_version=model.token_version,
        created_at=model.created_at,
        updated_at=model.updated_at,
    )


def _to_columns(user: User) -> dict[str, Any]:
    return {
        "id": user.id,
        "email": user.email,
        "password_hash": user.password_hash,
        "full_name": user.full_name,
        "phone": user.phone.value if user.phone else None,
        "avatar_url": user.avatar_url,
        "bio": user.bio,
        "role": user.role.value,
        "timezone": str(user.timezone),
        "locale": user.locale.value,
        "last_login_at": user.last_login_at,
        "deactivated_at": user.deactivated_at,
        "token_version": user.token_version,
        "created_at": user.created_at,
        "updated_at": user.updated_at,
    }


class SqlAlchemyUserRepository:
    def __init__(self, session: AsyncSession) -> None:
        self._session = session

    async def save(self, user: User) -> None:
        values = _to_columns(user)
        statement = insert(UserModel).values(**values)
        await self._session.execute(
            statement.on_conflict_do_update(
                index_elements=[UserModel.id],
                set_={column: statement.excluded[column] for column in _UPDATABLE},
            )
        )

    async def find_by_id(self, user_id: UserId) -> User | None:
        model = await self._session.get(UserModel, user_id)
        return _to_domain(model) if model else None

    async def find_by_email(self, email: str) -> User | None:
        model = (
            await self._session.execute(select(UserModel).where(UserModel.email == email))
        ).scalar_one_or_none()
        return _to_domain(model) if model else None

    async def exists_by_email(self, email: str) -> bool:
        found = (
            await self._session.execute(select(UserModel.id).where(UserModel.email == email))
        ).scalar_one_or_none()
        return found is not None

    async def find_by_ids(self, user_ids: Sequence[UserId]) -> list[User]:
        if not user_ids:
            return []
        models = (
            (await self._session.execute(select(UserModel).where(UserModel.id.in_(user_ids))))
            .scalars()
            .all()
        )
        return [_to_domain(model) for model in models]

    async def delete_by_id(self, user_id: UserId) -> None:
        await self._session.execute(delete(UserModel).where(UserModel.id == user_id))

    async def delete_deactivated_before(self, cutoff: datetime) -> int:
        deleted = await self._session.execute(
            delete(UserModel).where(UserModel.deactivated_at < cutoff).returning(UserModel.id)
        )
        return len(deleted.scalars().all())
