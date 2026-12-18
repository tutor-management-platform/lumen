import sys
from collections.abc import Sequence
from datetime import timedelta
from functools import lru_cache
from typing import Annotated, Literal

from cryptography.fernet import Fernet
from pydantic import AfterValidator, BeforeValidator, Field, SecretStr, ValidationError
from pydantic_settings import BaseSettings, NoDecode, SettingsConfigDict
from sqlalchemy import URL

GOOGLE_METADATA_URL = "https://accounts.google.com/.well-known/openid-configuration"


def _split_csv(value: str | list[str]) -> list[str]:
    if isinstance(value, str):
        return [item.strip() for item in value.split(",") if item.strip()]
    return value


def _fernet_key(value: SecretStr) -> SecretStr:
    try:
        Fernet(value.get_secret_value())
    except (ValueError, TypeError) as error:
        raise ValueError(
            "must be a Fernet key: 32 url-safe base64-encoded bytes, "
            "as produced by Fernet.generate_key()"
        ) from error
    return value


def _blank_to_none(value: object) -> object:
    return None if value == "" else value


CommaSeparated = Annotated[list[str], NoDecode, BeforeValidator(_split_csv)]
FernetKey = Annotated[SecretStr, AfterValidator(_fernet_key)]
Unset = BeforeValidator(_blank_to_none)


class DatabaseSettings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", env_file_encoding="utf-8", extra="ignore")

    postgres_db: str
    postgres_user: str
    postgres_password: SecretStr
    postgres_host: str = "localhost"
    postgres_port: int = 5432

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


class Settings(DatabaseSettings):
    jwt_secret: SecretStr = Field(min_length=32)
    access_token_expiration: timedelta = timedelta(minutes=15)
    refresh_token_expiration: timedelta = timedelta(days=7)
    password_reset_token_expiration: timedelta = timedelta(minutes=15)

    cookie_access_token_max_age: int = 900
    cookie_refresh_token_max_age: int = 604800
    cookie_secure: bool = False

    cors_allowed_origins: CommaSeparated = ["http://localhost:5173"]
    forwarded_allow_ips: CommaSeparated = ["127.0.0.1"]

    redis_url: str = "redis://localhost:6379/0"
    redis_timeout: timedelta = timedelta(milliseconds=250)

    google_client_id: str
    google_client_secret: SecretStr
    google_scope: str = "openid email profile"
    google_meet_scope: str = "https://www.googleapis.com/auth/meetings.space.created"
    google_calendar_scope: str = "https://www.googleapis.com/auth/calendar.app.created"
    zoom_client_id: str
    zoom_client_secret: SecretStr
    zoom_scope: str = "user:read:user"
    zoom_meeting_scope: str = "meeting:write:meeting"
    outbox_relay_enabled: bool = True
    oauth_token_encryption_key: FernetKey
    oauth_frontend_redirect_url: str = "http://localhost:5173/auth/callback"
    oauth_signup_redirect_url: str = "http://localhost:5173/auth/choose-role"
    oauth_meet_redirect_url: str = "http://localhost:5173/settings/integrations"
    oauth_redirect_uri: str | None = None
    oauth_integration_redirect_uri: str | None = None
    oauth_state_max_age: int = 600
    session_secret: SecretStr = Field(min_length=32)

    # Object storage
    s3_endpoint_url: Annotated[str | None, Unset] = None
    s3_access_key_id: Annotated[str | None, Unset] = None
    s3_secret_access_key: Annotated[SecretStr | None, Unset] = None
    s3_bucket: str
    s3_region: str = "us-east-1"
    s3_presigned_url_max_age: timedelta = timedelta(minutes=15)
    s3_max_upload_bytes: int = 104_857_600

    email_backend: Literal["log", "ses"]
    email_from: str
    frontend_url: str
    ses_region: str = "eu-central-1"


@lru_cache
def get_settings() -> Settings:
    return Settings()


def required_settings() -> list[str]:
    return sorted(
        name.upper() for name, field in Settings.model_fields.items() if field.is_required()
    )


def settings_problems() -> list[str]:
    try:
        Settings()
    except ValidationError as error:
        return [
            f"{'.'.join(map(str, problem['loc'])).upper()}: {problem['msg']}"
            for problem in error.errors()
        ]
    return []


def _lines(items: list[str]) -> str:
    return "".join(f"{item}\n" for item in items)


def main(argv: Sequence[str]) -> int:
    match list(argv):
        case ["schema"]:
            sys.stdout.write(_lines(required_settings()))
            return 0
        case ["check"]:
            problems = settings_problems()
            sys.stderr.write(_lines(problems))
            return 1 if problems else 0
        case _:
            sys.stderr.write("usage: python -m lumen.core.config check|schema\n")
            return 2


if __name__ == "__main__":  # pragma: no cover
    sys.exit(main(sys.argv[1:]))
