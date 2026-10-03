from pydantic import AwareDatetime, ConfigDict, Field
from uuid6 import uuid7

from lumen.identity.domain.enums import OAuthProvider
from lumen.shared.domain.ids import OAuthConnectionId, UserId
from lumen.shared.domain.mixins import TimestampMixin, utcnow
from lumen.shared.domain.value_objects import Email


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
    synced_calendar_id: str | None = Field(default=None, max_length=255)

    def update_tokens(
        self,
        access_token: str | None,
        refresh_token: str | None,
        token_expires_at: AwareDatetime | None,
        scope: str | None = None,
    ) -> None:
        self.access_token = access_token
        if refresh_token is not None:
            self.refresh_token = refresh_token
        self.token_expires_at = token_expires_at
        if scope is not None:
            self.scope = scope
        self.updated_at = utcnow()

    def has_scope(self, scope: str) -> bool:
        return scope in (self.scope or "").split()

    def __eq__(self, other: object) -> bool:
        if not isinstance(other, OAuthConnection):
            return NotImplemented
        return self.id == other.id

    def __hash__(self) -> int:
        return hash(self.id)
