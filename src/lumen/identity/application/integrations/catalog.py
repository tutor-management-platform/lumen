from collections.abc import Iterable, Iterator, Mapping
from dataclasses import dataclass
from typing import Self

from lumen.core.config import Settings
from lumen.core.errors import InvalidInputError, ResourceNotFoundError
from lumen.identity.domain.entities import OAuthConnection
from lumen.identity.domain.enums import IntegrationPermission, OAuthProvider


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
