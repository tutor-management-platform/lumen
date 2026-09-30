import re
from datetime import timedelta

import pytest
from cryptography.fernet import Fernet
from pydantic import ValidationError

from lumen.core.config import Settings

REQUIRED = [
    "POSTGRES_DB",
    "POSTGRES_USER",
    "POSTGRES_PASSWORD",
    "JWT_SECRET",
    "SESSION_SECRET",
    "GOOGLE_CLIENT_ID",
    "GOOGLE_CLIENT_SECRET",
    "OAUTH_TOKEN_ENCRYPTION_KEY",
]


@pytest.fixture
def env(monkeypatch, test_env):
    for key, value in test_env.items():
        monkeypatch.setenv(key, value)
    return monkeypatch


class TestSettings:
    def test_reads_required_values_from_environment(self, env):
        settings = Settings(_env_file=None)

        assert settings.postgres_db == "lumen"
        assert settings.jwt_secret.get_secret_value() == "jwt-secret-long-enough-for-hs256-x"

    @pytest.mark.parametrize("missing", REQUIRED)
    def test_missing_required_value_fails(self, env, missing):
        env.delenv(missing)

        with pytest.raises(ValidationError):
            Settings(_env_file=None)

    def test_every_required_name_is_a_field(self):
        assert {name.lower() for name in REQUIRED} <= set(Settings.model_fields)

    def test_secrets_are_not_exposed_in_repr(self, env):
        settings = Settings(_env_file=None)

        assert "s3cr3t" not in repr(settings)
        assert "jwt-secret" not in repr(settings)


class TestDatabaseUrl:
    def test_builds_async_dsn(self, env):
        settings = Settings(_env_file=None)

        url = settings.database_url

        assert url.drivername == "postgresql+asyncpg"
        assert url.database == "lumen"
        assert url.host == "localhost"
        assert url.port == 5432

    def test_escapes_special_characters_in_password(self, env):
        env.setenv("POSTGRES_PASSWORD", "p@ss:w/ord")

        rendered = settings_dsn()

        assert "p%40ss%3Aw%2Ford" in rendered


class TestCorsOrigins:
    def test_defaults_to_local_frontend(self, env):
        assert Settings(_env_file=None).cors_allowed_origins == ["http://localhost:5173"]

    def test_parses_comma_separated_list(self, env):
        env.setenv("CORS_ALLOWED_ORIGINS", "https://a.io, https://b.io")

        assert Settings(_env_file=None).cors_allowed_origins == ["https://a.io", "https://b.io"]


def settings_dsn() -> str:
    return Settings(_env_file=None).database_url.render_as_string(hide_password=False)


class TestJwtSecret:
    def test_rejects_a_secret_too_short_for_hs256(self, env):
        env.setenv("JWT_SECRET", "short")

        with pytest.raises(ValidationError, match="jwt_secret"):
            Settings(_env_file=None)

    def test_accepts_a_secret_of_at_least_32_characters(self, env):
        env.setenv("JWT_SECRET", "x" * 32)

        assert Settings(_env_file=None).jwt_secret.get_secret_value() == "x" * 32


class TestSessionSecret:
    def test_rejects_a_secret_too_short_to_sign_with(self, env):
        env.setenv("SESSION_SECRET", "short")

        with pytest.raises(ValidationError, match="session_secret"):
            Settings(_env_file=None)

    def test_is_not_the_jwt_secret(self, env):
        settings = Settings(_env_file=None)

        assert settings.session_secret != settings.jwt_secret


class TestOAuthTokenEncryptionKey:
    def test_accepts_a_generated_fernet_key(self, env):
        key = Fernet.generate_key().decode()
        env.setenv("OAUTH_TOKEN_ENCRYPTION_KEY", key)

        assert Settings(_env_file=None).oauth_token_encryption_key.get_secret_value() == key

    @pytest.mark.parametrize("key", ["", "encryption-key", "x" * 44, "c2hvcnQ="])
    def test_rejects_a_key_fernet_cannot_use(self, env, key):
        env.setenv("OAUTH_TOKEN_ENCRYPTION_KEY", key)

        with pytest.raises(ValidationError, match="oauth_token_encryption_key"):
            Settings(_env_file=None)

    def test_says_how_to_generate_one(self, env):
        env.setenv("OAUTH_TOKEN_ENCRYPTION_KEY", "encryption-key")

        with pytest.raises(ValidationError, match=re.escape("Fernet.generate_key")):
            Settings(_env_file=None)


class TestRateLimits:
    def test_defaults_are_production_safe(self, env):
        settings = Settings(_env_file=None)

        assert (settings.login_rate_limit, settings.login_rate_window) == (5, timedelta(minutes=15))
        assert (settings.register_rate_limit, settings.register_rate_window) == (
            10,
            timedelta(hours=1),
        )
        assert (settings.refresh_rate_limit, settings.refresh_rate_window) == (
            30,
            timedelta(minutes=1),
        )

    def test_each_endpoint_is_configured_independently(self, env):
        env.setenv("LOGIN_RATE_LIMIT", "3")
        env.setenv("REGISTER_RATE_WINDOW", "PT10M")

        settings = Settings(_env_file=None)

        assert settings.login_rate_limit == 3
        assert settings.register_rate_limit == 10
        assert settings.register_rate_window == timedelta(minutes=10)

    def test_rejects_a_non_positive_limit(self, env):
        env.setenv("REFRESH_RATE_LIMIT", "0")

        with pytest.raises(ValidationError):
            Settings(_env_file=None)


class TestForwardedAllowIps:
    def test_trusts_only_localhost_by_default(self, env):
        assert Settings(_env_file=None).forwarded_allow_ips == ["127.0.0.1"]

    def test_parses_comma_separated_list(self, env):
        env.setenv("FORWARDED_ALLOW_IPS", "10.0.0.0/8, 172.16.0.1")

        assert Settings(_env_file=None).forwarded_allow_ips == ["10.0.0.0/8", "172.16.0.1"]
