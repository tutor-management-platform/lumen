import pytest
from pydantic import ValidationError

from lumen.core.config import Settings

REQUIRED_ENV = {
    "POSTGRES_DB": "lumen",
    "POSTGRES_USER": "lumen",
    "POSTGRES_PASSWORD": "s3cr3t",
    "JWT_SECRET": "jwt-secret-long-enough-for-hs256-x",
    "GOOGLE_CLIENT_ID": "client-id",
    "GOOGLE_CLIENT_SECRET": "client-secret",
    "OAUTH_TOKEN_ENCRYPTION_KEY": "encryption-key",
}


@pytest.fixture
def env(monkeypatch):
    for key, value in REQUIRED_ENV.items():
        monkeypatch.setenv(key, value)
    return monkeypatch


class TestSettings:
    def test_reads_required_values_from_environment(self, env):
        settings = Settings(_env_file=None)

        assert settings.postgres_db == "lumen"
        assert settings.jwt_secret.get_secret_value() == "jwt-secret-long-enough-for-hs256-x"

    @pytest.mark.parametrize("missing", sorted(REQUIRED_ENV))
    def test_missing_required_value_fails(self, env, missing):
        env.delenv(missing)

        with pytest.raises(ValidationError):
            Settings(_env_file=None)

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
