from collections.abc import Sequence
from datetime import datetime
from typing import Any

from sqlalchemy import delete, func, insert, select, update
from sqlalchemy.ext.asyncio import AsyncSession

from lumen.core.db.mapper import BaseMapper
from lumen.identity.application.ports import TokenEncryptor
from lumen.identity.domain.oauth import OAuthConnection, OAuthProvider
from lumen.identity.domain.ports import (
    OAuthConnectionRepository,
    TutorProfileRepository,
    UserRepository,
)
from lumen.identity.domain.user import TutorProfile, User
from lumen.identity.infrastructure.models import OAuthConnectionModel, TutorProfileModel, UserModel
from lumen.shared.domain.ids import UserId
from lumen.shared.domain.value_objects import Money


class UserMapper(BaseMapper[User, UserModel]):
    def __init__(self) -> None:
        super().__init__(User, UserModel)

    def to_dict(self, entity: User) -> dict[str, Any]:
        return super().to_dict(entity) | {
            "role": entity.role.value,
            "timezone": str(entity.timezone),
        }


user_mapper = UserMapper()


class TutorProfileMapper(BaseMapper[TutorProfile, TutorProfileModel]):
    def __init__(self) -> None:
        super().__init__(TutorProfile, TutorProfileModel)

    def to_domain(self, model: TutorProfileModel) -> TutorProfile:
        return TutorProfile(
            user_id=model.user_id,
            default_lesson_price=Money.of(model.default_lesson_price, model.currency),
            created_at=model.created_at,
            updated_at=model.updated_at,
        )

    def to_dict(self, entity: TutorProfile) -> dict[str, Any]:
        price = entity.default_lesson_price
        return {
            "user_id": entity.user_id,
            "default_lesson_price": price.amount if price else None,
            "currency": price.currency if price else "PLN",
            "created_at": entity.created_at,
            "updated_at": entity.updated_at,
        }


tutor_profile_mapper = TutorProfileMapper()


class OAuthConnectionMapper(BaseMapper[OAuthConnection, OAuthConnectionModel]):
    def __init__(self, encryptor: TokenEncryptor) -> None:
        super().__init__(OAuthConnection, OAuthConnectionModel)
        self.encryptor = encryptor

    def to_domain(self, model: OAuthConnectionModel) -> OAuthConnection:
        return OAuthConnection(
            id=model.id,
            user_id=model.user_id,
            provider=OAuthProvider(model.provider),
            provider_user_id=model.provider_user_id,
            provider_account_email=model.provider_account_email,
            access_token=self.encryptor.decrypt(model.access_token_encrypted),
            refresh_token=self.encryptor.decrypt(model.refresh_token_encrypted),
            token_expires_at=model.token_expires_at,
            scope=model.scope,
            created_at=model.created_at,
            updated_at=model.updated_at,
        )

    def to_dict(self, entity: OAuthConnection) -> dict[str, Any]:
        return {
            "id": entity.id,
            "user_id": entity.user_id,
            "provider": entity.provider.value,
            "provider_user_id": entity.provider_user_id,
            "provider_account_email": entity.provider_account_email,
            "access_token_encrypted": self.encryptor.encrypt(entity.access_token),
            "refresh_token_encrypted": self.encryptor.encrypt(entity.refresh_token),
            "token_expires_at": entity.token_expires_at,
            "scope": entity.scope,
            "created_at": entity.created_at,
            "updated_at": entity.updated_at,
        }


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

    async def record_login(self, user: User) -> None:
        await self.session.execute(
            update(UserModel)
            .where(UserModel.id == user.id)
            .values(last_login_at=user.last_login_at, updated_at=user.updated_at)
        )

    async def get_by_id(self, user_id: UserId) -> User | None:
        model = await self.session.get(UserModel, user_id)
        return user_mapper.to_domain(model) if model else None

    async def get_for_update(self, user_id: UserId) -> User | None:
        model = (
            await self.session.execute(
                select(UserModel)
                .where(UserModel.id == user_id)
                .with_for_update(key_share=True)
                .execution_options(populate_existing=True)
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


class SqlAlchemyOAuthConnectionRepository(OAuthConnectionRepository):
    def __init__(self, session: AsyncSession, encryptor: TokenEncryptor) -> None:
        self.session = session
        self.mapper = OAuthConnectionMapper(encryptor)

    async def create(self, connection: OAuthConnection) -> None:
        await self.session.execute(
            insert(OAuthConnectionModel).values(**self.mapper.to_dict(connection))
        )

    async def update(self, connection: OAuthConnection) -> None:
        values = self.mapper.to_dict(connection)
        await self.session.execute(
            update(OAuthConnectionModel)
            .where(OAuthConnectionModel.id == values.pop("id"))
            .values(**values)
        )

    async def get_by_provider_user_id(
        self, provider: OAuthProvider, provider_user_id: str, *, for_update: bool = False
    ) -> OAuthConnection | None:
        statement = select(OAuthConnectionModel).where(
            OAuthConnectionModel.provider == provider.value,
            OAuthConnectionModel.provider_user_id == provider_user_id,
        )
        if for_update:
            statement = statement.with_for_update().execution_options(populate_existing=True)
        model = (await self.session.execute(statement)).scalar_one_or_none()
        return self.mapper.to_domain(model) if model else None

    async def get_by_user_id(
        self, user_id: UserId, provider: OAuthProvider, *, for_update: bool = False
    ) -> OAuthConnection | None:
        statement = select(OAuthConnectionModel).where(
            OAuthConnectionModel.user_id == user_id,
            OAuthConnectionModel.provider == provider.value,
        )
        if for_update:
            statement = statement.with_for_update().execution_options(populate_existing=True)
        model = (await self.session.execute(statement)).scalar_one_or_none()
        return self.mapper.to_domain(model) if model else None
