from sqlalchemy import select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession

from lumen.identity.domain.entities import OAuthConnection
from lumen.identity.domain.enums import OAuthProvider
from lumen.identity.domain.interfaces.repositories import IOAuthConnectionRepository
from lumen.identity.domain.interfaces.security import ITokenEncryptor
from lumen.identity.infrastructure.db.mappers import OAuthConnectionMapper
from lumen.identity.infrastructure.db.models import OAuthConnectionModel
from lumen.shared.domain.ids import UserId

UPDATABLE = (
    "provider_account_email",
    "access_token_encrypted",
    "refresh_token_encrypted",
    "token_expires_at",
    "scope",
    "synced_calendar_id",
    "updated_at",
)


class SqlAlchemyOAuthConnectionRepository(IOAuthConnectionRepository):
    def __init__(self, session: AsyncSession, encryptor: ITokenEncryptor) -> None:
        self.session = session
        self.mapper = OAuthConnectionMapper(encryptor)

    async def save(self, connection: OAuthConnection) -> None:
        statement = insert(OAuthConnectionModel).values(**self.mapper.to_columns(connection))
        await self.session.execute(
            statement.on_conflict_do_update(
                index_elements=[
                    OAuthConnectionModel.provider,
                    OAuthConnectionModel.provider_user_id,
                ],
                set_={column: statement.excluded[column] for column in UPDATABLE},
            )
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
        self, user_id: UserId, provider: OAuthProvider
    ) -> OAuthConnection | None:
        model = (
            await self.session.execute(
                select(OAuthConnectionModel).where(
                    OAuthConnectionModel.user_id == user_id,
                    OAuthConnectionModel.provider == provider.value,
                )
            )
        ).scalar_one_or_none()
        return self.mapper.to_domain(model) if model else None
