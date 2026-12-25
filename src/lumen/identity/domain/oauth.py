from collections.abc import Iterable
from enum import StrEnum

from pydantic import AwareDatetime, ConfigDict, Field
from uuid6 import uuid7

from lumen.shared.domain.ids import OAuthConnectionId, UserId
from lumen.shared.domain.mixins import TimestampMixin, utcnow
from lumen.shared.domain.value_objects import Email


class OAuthProvider(StrEnum):
    GOOGLE = "GOOGLE"
    ZOOM = "ZOOM"


class IntegrationPermission(StrEnum):
    MEET = "MEET"
    CALENDAR = "CALENDAR"
    ZOOM_MEETING = "ZOOM_MEETING"


class OAuthConnection(TimestampMixin):
    model_config = ConfigDict(from_attributes=True)

    id: OAuthConnectionId = Field(default_factory=lambda: OAuthConnectionId(uuid7()))
    user_id: UserId
    provider: OAuthProvider
    provider_user_id: str = Field(min_length=1, max_length=255)
    provider_account_email: Email | None = None
    access_token: str | None = None
    refresh_token: str | None = None
    token_expires_at: AwareDatetime | None = None
    scope: str | None = Field(default=None, max_length=512)

    @property
    def scopes(self) -> list[str]:
        return (self.scope or "").split()

    def renew_tokens(
        self,
        access_token: str | None,
        refresh_token: str | None,
        token_expires_at: AwareDatetime | None,
        scope: str | None = None,
    ) -> None:
        self._store_tokens(access_token, refresh_token, token_expires_at)
        if scope is not None and self.scope is not None:
            granted = scope.split()
            self.scope = _join(item for item in self.scopes if item in granted)

    def grant_tokens(
        self,
        access_token: str | None,
        refresh_token: str | None,
        token_expires_at: AwareDatetime | None,
        scope: str | None,
        requested: str,
    ) -> None:
        self._store_tokens(access_token, refresh_token, token_expires_at)
        granted = (scope or requested).split()
        kept = [item for item in self.scopes if item in granted]
        added = [item for item in requested.split() if item in granted]
        self.scope = _join([*kept, *added])

    def drop_scopes(self, scopes: Iterable[str]) -> None:
        dropped = set(scopes)
        self.scope = _join(item for item in self.scopes if item not in dropped)
        self.updated_at = utcnow()

    def clear_tokens(self) -> None:
        self.access_token = None
        self.refresh_token = None
        self.token_expires_at = None
        self.scope = None
        self.updated_at = utcnow()

    def has_scope(self, scope: str) -> bool:
        return scope in self.scopes

    def has_scopes(self, scopes: Iterable[str]) -> bool:
        return all(self.has_scope(scope) for scope in scopes)

    def _store_tokens(
        self,
        access_token: str | None,
        refresh_token: str | None,
        token_expires_at: AwareDatetime | None,
    ) -> None:
        self.access_token = access_token
        if refresh_token is not None:
            self.refresh_token = refresh_token
        self.token_expires_at = token_expires_at
        self.updated_at = utcnow()

    def __eq__(self, other: object) -> bool:
        if not isinstance(other, OAuthConnection):
            return NotImplemented
        return self.id == other.id

    def __hash__(self) -> int:
        return hash(self.id)


def _join(scopes: Iterable[str]) -> str | None:
    return " ".join(dict.fromkeys(scopes)) or None
