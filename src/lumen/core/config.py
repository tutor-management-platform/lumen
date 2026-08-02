from datetime import timedelta
from functools import lru_cache
from typing import Annotated

from pydantic import BeforeValidator, SecretStr
from pydantic_settings import BaseSettings, NoDecode, SettingsConfigDict
from sqlalchemy import URL


def _split_csv(value: str | list[str]) -> list[str]:
    if isinstance(value, str):
        return [item.strip() for item in value.split(",") if item.strip()]
    return value


# NoDecode stops pydantic-settings from JSON-decoding the raw value first.
CommaSeparated = Annotated[list[str], NoDecode, BeforeValidator(_split_csv)]


class Settings(BaseSettings):
    """Application settings, read from the environment.

    Secrets have no defaults on purpose: the application refuses to start
    rather than fall back to a value committed to the repository.
    """

    model_config = SettingsConfigDict(env_file=".env", env_file_encoding="utf-8", extra="ignore")

    # Database
    postgres_db: str
    postgres_user: str
    postgres_password: SecretStr
    postgres_host: str = "localhost"
    postgres_port: int = 5432

    # Tokens
    jwt_secret: SecretStr
    access_token_expiration: timedelta = timedelta(minutes=15)
    refresh_token_expiration: timedelta = timedelta(days=7)

    # Auth cookies
    cookie_access_token_max_age: int = 900
    cookie_refresh_token_max_age: int = 604800
    cookie_secure: bool = False

    # CORS
    cors_allowed_origins: CommaSeparated = ["http://localhost:5173"]

    # OAuth
    google_client_id: str
    google_client_secret: SecretStr
    oauth_token_encryption_key: SecretStr
    oauth_frontend_redirect_url: str = "http://localhost:5173/auth/callback"

    @property
    def database_url(self) -> URL:
        return URL.create(
            drivername="postgresql+asyncpg",
            username=self.postgres_user,
            password=self.postgres_password.get_secret_value(),
            host=self.postgres_host,
            port=self.postgres_port,
            database=self.postgres_db,
        )


@lru_cache
def get_settings() -> Settings:
    return Settings()
