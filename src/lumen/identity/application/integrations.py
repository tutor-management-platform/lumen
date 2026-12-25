import logging
from collections.abc import Iterable, Iterator, Mapping
from dataclasses import dataclass
from datetime import timedelta
from typing import Self, TypeGuard

from pydantic import BaseModel

from lumen.core.config import Settings
from lumen.core.db.uow import UnitOfWork
from lumen.core.errors import (
    ExternalServiceError,
    InvalidGrantError,
    InvalidInputError,
    ResourceNotFoundError,
)
from lumen.core.outbox import Outbox
from lumen.identity.application.oauth import OAuthUserInfo
from lumen.identity.application.ports import ProviderTokenRefresher, ProviderTokenRevoker
from lumen.identity.domain.exceptions import OAuthAccountConflictError
from lumen.identity.domain.oauth import IntegrationPermission, OAuthConnection, OAuthProvider
from lumen.identity.domain.ports import OAuthConnectionRepository
from lumen.shared.domain.ids import UserId
from lumen.shared.domain.mixins import utcnow
from lumen.shared.domain.value_objects import Email

log = logging.getLogger(__name__)


@dataclass(frozen=True)
class Integration:
    provider: OAuthProvider
    sign_in_scopes: tuple[str, ...]
    permissions: Mapping[IntegrationPermission, tuple[str, ...]]

    def scopes_of(self, permission: IntegrationPermission) -> tuple[str, ...]:
        try:
            return self.permissions[permission]
        except KeyError as error:
            raise InvalidInputError(f"{self.provider} has no {permission} permission") from error

    def consent_scope(self, permissions: Iterable[IntegrationPermission]) -> str:
        requested = [scope for permission in permissions for scope in self.scopes_of(permission)]
        return " ".join(dict.fromkeys([*self.sign_in_scopes, *requested]))

    def is_enabled(
        self, connection: OAuthConnection | None, permission: IntegrationPermission
    ) -> bool:
        return connection is not None and connection.has_scopes(self.scopes_of(permission))

    def enabled_permissions(
        self, connection: OAuthConnection | None
    ) -> list[IntegrationPermission]:
        return [
            permission for permission in self.permissions if self.is_enabled(connection, permission)
        ]


class IntegrationCatalog:
    def __init__(self, integrations: Iterable[Integration]) -> None:
        self._integrations = {integration.provider: integration for integration in integrations}

    @classmethod
    def build_integration_catalog(cls, settings: Settings) -> Self:
        return cls(
            [
                Integration(
                    provider=OAuthProvider.GOOGLE,
                    sign_in_scopes=tuple(settings.google_scope.split()),
                    permissions={
                        IntegrationPermission.MEET: tuple(settings.google_meet_scope.split()),
                        IntegrationPermission.CALENDAR: tuple(
                            settings.google_calendar_scope.split()
                        ),
                    },
                ),
                Integration(
                    provider=OAuthProvider.ZOOM,
                    sign_in_scopes=tuple(settings.zoom_scope.split()),
                    permissions={
                        IntegrationPermission.ZOOM_MEETING: tuple(
                            settings.zoom_meeting_scope.split()
                        ),
                    },
                ),
            ]
        )

    def __iter__(self) -> Iterator[Integration]:
        return iter(self._integrations.values())

    def get(self, provider: OAuthProvider) -> Integration:
        try:
            return self._integrations[provider]
        except KeyError as error:
            raise ResourceNotFoundError("Integration", provider) from error


class PermissionStatus(BaseModel):
    permission: IntegrationPermission
    enabled: bool


class IntegrationStatus(BaseModel):
    provider: OAuthProvider
    connected: bool
    account_email: Email | None
    permissions: list[PermissionStatus]


class IntegrationPermissionsChanged(BaseModel):
    provider: OAuthProvider


class ListIntegrationsUseCase:
    def __init__(
        self, oauth_connection_repo: OAuthConnectionRepository, catalog: IntegrationCatalog
    ) -> None:
        self.oauth_connection_repo = oauth_connection_repo
        self.catalog = catalog

    async def __call__(self, user_id: UserId) -> list[IntegrationStatus]:
        return [await self._status(user_id, integration) for integration in self.catalog]

    async def _status(self, user_id: UserId, integration: Integration) -> IntegrationStatus:
        connection = await self.oauth_connection_repo.get_by_user_id(user_id, integration.provider)
        return IntegrationStatus(
            provider=integration.provider,
            connected=connection is not None,
            account_email=connection.provider_account_email if connection else None,
            permissions=[
                PermissionStatus(
                    permission=permission, enabled=integration.is_enabled(connection, permission)
                )
                for permission in integration.permissions
            ],
        )


class LinkProviderAccountUseCase:
    def __init__(
        self, uow: UnitOfWork, oauth_connection_repo: OAuthConnectionRepository, outbox: Outbox
    ) -> None:
        self.uow = uow
        self.oauth_connection_repo = oauth_connection_repo
        self.outbox = outbox

    async def __call__(self, user_id: UserId, info: OAuthUserInfo, requested_scope: str) -> None:
        connection = await self.oauth_connection_repo.get_by_provider_user_id(
            info.provider, info.provider_user_id
        )
        if connection is None:
            await self._connect(user_id, info, requested_scope)
        elif connection.user_id != user_id:
            raise OAuthAccountConflictError(f"This {info.provider} account belongs to another user")
        else:
            _grant(connection, info, requested_scope)
            await self.oauth_connection_repo.update(connection)

        await self.outbox.enqueue(user_id, IntegrationPermissionsChanged(provider=info.provider))
        await self.uow.commit()

    async def _connect(self, user_id: UserId, info: OAuthUserInfo, requested_scope: str) -> None:
        if await self.oauth_connection_repo.get_by_user_id(user_id, info.provider) is not None:
            raise OAuthAccountConflictError(f"Another {info.provider} account is already connected")

        connection = OAuthConnection(
            user_id=user_id, provider=info.provider, provider_user_id=info.provider_user_id
        )
        _grant(connection, info, requested_scope)
        await self.oauth_connection_repo.create(connection)


def _grant(connection: OAuthConnection, info: OAuthUserInfo, requested_scope: str) -> None:
    connection.provider_account_email = info.email
    connection.grant_tokens(
        info.access_token, info.refresh_token, info.token_expires_at, info.scope, requested_scope
    )


class DisableIntegrationPermissionUseCase:
    def __init__(
        self,
        uow: UnitOfWork,
        oauth_connection_repo: OAuthConnectionRepository,
        catalog: IntegrationCatalog,
        token_revokers: Mapping[OAuthProvider, ProviderTokenRevoker],
        outbox: Outbox,
    ) -> None:
        self.uow = uow
        self.oauth_connection_repo = oauth_connection_repo
        self.catalog = catalog
        self.token_revokers = token_revokers
        self.outbox = outbox

    async def __call__(
        self, user_id: UserId, provider: OAuthProvider, permission: IntegrationPermission
    ) -> None:
        integration = self.catalog.get(provider)
        connection = await self.oauth_connection_repo.get_by_user_id(user_id, provider)
        if connection is None or not integration.is_enabled(connection, permission):
            return

        connection.drop_scopes(integration.scopes_of(permission))
        if not integration.enabled_permissions(connection):
            await self._revoke(connection)
            connection.clear_tokens()

        await self.oauth_connection_repo.update(connection)
        await self.outbox.enqueue(user_id, IntegrationPermissionsChanged(provider=provider))
        await self.uow.commit()

    async def _revoke(self, connection: OAuthConnection) -> None:
        token = connection.refresh_token or connection.access_token
        if token is None:
            return
        try:
            await self.token_revokers[connection.provider].revoke_token(token)
        except ExternalServiceError as error:
            log.warning(
                "Could not revoke the %s grant of user %s: %s",
                connection.provider,
                connection.user_id,
                error,
            )


class GetProviderAccessTokenUseCase:
    def __init__(
        self,
        oauth_connection_repo: OAuthConnectionRepository,
        token_refresher: ProviderTokenRefresher,
        provider: OAuthProvider,
        required_scopes: tuple[str, ...],
    ) -> None:
        self.oauth_connection_repo = oauth_connection_repo
        self.token_refresher = token_refresher
        self.provider = provider
        self.required_scopes = required_scopes

    async def __call__(self, user_id: UserId) -> str | None:
        connection = await self.oauth_connection_repo.get_by_user_id(user_id, self.provider)
        if not self._grants_access(connection):
            return None
        if _is_live(connection):
            return connection.access_token

        connection = await self.oauth_connection_repo.get_by_user_id(
            user_id, self.provider, for_update=True
        )
        if not self._grants_access(connection):
            return None
        if _is_live(connection):
            return connection.access_token
        if connection.refresh_token is None:
            return None

        try:
            token = await self.token_refresher.refresh(connection.refresh_token)
        except InvalidGrantError:
            log.warning(
                "%s no longer accepts the grant of user %s, forgetting it", self.provider, user_id
            )
            connection.clear_tokens()
            await self.oauth_connection_repo.update(connection)
            return None

        connection.renew_tokens(
            token.access_token, token.refresh_token, token.expires_at, token.scope
        )
        await self.oauth_connection_repo.update(connection)
        return token.access_token

    def _grants_access(self, connection: OAuthConnection | None) -> TypeGuard[OAuthConnection]:
        return connection is not None and connection.has_scopes(self.required_scopes)


def _is_live(connection: OAuthConnection) -> bool:
    expires_at = connection.token_expires_at
    return bool(
        connection.access_token and expires_at and expires_at > utcnow() + timedelta(minutes=1)
    )
