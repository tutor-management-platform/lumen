from sqlalchemy import insert, select, update
from sqlalchemy.ext.asyncio import AsyncSession

from lumen.identity.domain.entities import OAuthConnection
from lumen.identity.domain.enums import OAuthProvider
from lumen.identity.domain.interfaces.repositories import OAuthConnectionRepository
from lumen.identity.domain.interfaces.security import TokenEncryptor
from lumen.identity.infrastructure.db.mappers import OAuthConnectionMapper
from lumen.identity.infrastructure.db.models import OAuthConnectionModel
from lumen.shared.domain.ids import UserId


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
        self, provider: OAuthProvider, provider_user_id: str
    ) -> OAuthConnection | None:
        model = (
            await self.session.execute(
                select(OAuthConnectionModel).where(
                    OAuthConnectionModel.provider == provider.value,
                    OAuthConnectionModel.provider_user_id == provider_user_id,
                )
            )
        ).scalar_one_or_none()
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
