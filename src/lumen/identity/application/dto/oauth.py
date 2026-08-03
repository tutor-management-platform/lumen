from pydantic import AwareDatetime, BaseModel, ConfigDict, Field

from lumen.identity.domain.enums import OAuthProvider
from lumen.shared.domain.value_objects import Email


class OAuthUserInfo(BaseModel):
    model_config = ConfigDict(extra="forbid")

    provider: OAuthProvider
    provider_user_id: str = Field(min_length=1, max_length=255)
    email: Email
    full_name: str | None = Field(default=None, max_length=150)
    avatar_url: str | None = Field(default=None, max_length=2048)
    access_token: str | None = None
    refresh_token: str | None = None
    token_expires_at: AwareDatetime | None = None
    scope: str | None = Field(default=None, max_length=512)
