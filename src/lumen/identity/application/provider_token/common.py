from pydantic import AwareDatetime, BaseModel


class ProviderAccessToken(BaseModel):
    access_token: str
    refresh_token: str | None = None
    expires_at: AwareDatetime
    scope: str | None = None
