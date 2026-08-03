from typing import Any

from lumen.identity.domain.entities import OAuthConnection
from lumen.identity.domain.enums import OAuthProvider
from lumen.identity.domain.interfaces.security import ITokenEncryptor
from lumen.identity.infrastructure.db.mappers.base import BaseMapper
from lumen.identity.infrastructure.db.models import OAuthConnectionModel


class OAuthConnectionMapper(BaseMapper[OAuthConnection, OAuthConnectionModel]):
    def __init__(self, encryptor: ITokenEncryptor) -> None:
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
            synced_calendar_id=model.synced_calendar_id,
            created_at=model.created_at,
            updated_at=model.updated_at,
        )

    def to_columns(self, entity: OAuthConnection) -> dict[str, Any]:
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
            "synced_calendar_id": entity.synced_calendar_id,
            "created_at": entity.created_at,
            "updated_at": entity.updated_at,
        }
