import re

import pytest
from cryptography.fernet import Fernet
from pydantic import ValidationError

from lumen.core.config import DatabaseSettings, Settings, main

REQUIRED = [
    "POSTGRES_DB",
    "POSTGRES_USER",
    "POSTGRES_PASSWORD",
    "JWT_SECRET",
    "SESSION_SECRET",
    "GOOGLE_CLIENT_ID",
    "GOOGLE_CLIENT_SECRET",
    "ZOOM_CLIENT_ID",
    "ZOOM_CLIENT_SECRET",
    "OAUTH_TOKEN_ENCRYPTION_KEY",
    "S3_BUCKET",
    "EMAIL_BACKEND",
    "EMAIL_FROM",
    "FRONTEND_URL",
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


class TestForwardedAllowIps:
    def test_trusts_only_localhost_by_default(self, env):
        assert Settings(_env_file=None).forwarded_allow_ips == ["127.0.0.1"]

    def test_parses_comma_separated_list(self, env):
        env.setenv("FORWARDED_ALLOW_IPS", "10.0.0.0/8, 172.16.0.1")

        assert Settings(_env_file=None).forwarded_allow_ips == ["10.0.0.0/8", "172.16.0.1"]


class TestGoogleScopes:
    def test_asks_for_the_profile_on_login_by_default(self, env):
        assert Settings(_env_file=None).google_scope == "openid email profile"

    def test_asks_to_create_meet_spaces_by_default(self, env):
        assert (
            Settings(_env_file=None).google_meet_scope
            == "https://www.googleapis.com/auth/meetings.space.created"
        )


class TestZoomScopes:
    def test_reads_the_zoom_profile_on_connect_by_default(self, env):
        assert Settings(_env_file=None).zoom_scope == "user:read:user"

    def test_asks_to_create_meetings_by_default(self, env):
        assert Settings(_env_file=None).zoom_meeting_scope == "meeting:write:meeting"


class TestMeetRedirect:
    def test_lands_on_the_local_integrations_settings_by_default(self, env):
        assert (
            Settings(_env_file=None).oauth_meet_redirect_url
            == "http://localhost:5173/settings/integrations"
        )


class TestSignupRedirect:
    def test_lands_on_the_local_role_picker_by_default(self, env):
        assert (
            Settings(_env_file=None).oauth_signup_redirect_url
            == "http://localhost:5173/auth/choose-role"
        )


class TestEmailSettings:
    def test_sends_from_frankfurt_by_default(self, env):
        assert Settings(_env_file=None).ses_region == "eu-central-1"

    def test_reads_the_ses_backend_and_sender(self, env):
        env.setenv("EMAIL_BACKEND", "ses")
        env.setenv("EMAIL_FROM", "Lumen <no-reply@lumenapp.lol>")

        settings = Settings(_env_file=None)

        assert settings.email_backend == "ses"
        assert settings.email_from == "Lumen <no-reply@lumenapp.lol>"

    @pytest.mark.parametrize("backend", ["smtp", "SES"])
    def test_an_unknown_backend_refuses_to_start(self, env, backend):
        env.setenv("EMAIL_BACKEND", backend)

        with pytest.raises(ValidationError):
            Settings(_env_file=None)


class TestCommandLine:
    @pytest.fixture(autouse=True)
    def outside_the_repository(self, monkeypatch, tmp_path):
        monkeypatch.chdir(tmp_path)

    def test_schema_lists_the_required_settings_sorted(self, capsys):
        assert main(["schema"]) == 0

        names = capsys.readouterr().out.splitlines()
        assert names == sorted(REQUIRED)

    def test_check_passes_a_complete_environment(self, env, capsys):
        assert main(["check"]) == 0

        assert capsys.readouterr().err == ""

    def test_check_names_every_missing_setting(self, env, capsys):
        env.delenv("ZOOM_CLIENT_ID")
        env.delenv("EMAIL_FROM")

        assert main(["check"]) == 1

        problems = capsys.readouterr().err.splitlines()
        assert problems == ["ZOOM_CLIENT_ID: Field required", "EMAIL_FROM: Field required"]

    def test_check_never_prints_a_value(self, env, capsys):
        env.setenv("JWT_SECRET", "too-short-to-be-a-secret")

        assert main(["check"]) == 1

        err = capsys.readouterr().err
        assert err.startswith("JWT_SECRET: ")
        assert "too-short-to-be-a-secret" not in err

    @pytest.mark.parametrize("argv", [[], ["validate"], ["check", "extra"]])
    def test_anything_else_prints_usage(self, argv, capsys):
        assert main(argv) == 2

        assert "usage" in capsys.readouterr().err


class TestDatabaseSettings:
    @pytest.fixture
    def database_only(self, env, test_env):
        for key in test_env:
            if not key.startswith("POSTGRES_"):
                env.delenv(key)
        return env

    def test_needs_only_the_postgres_settings(self, database_only):
        url = DatabaseSettings(_env_file=None).database_url

        assert url.database == "lumen"
        assert url.username == "lumen"

    def test_the_application_needs_more(self, database_only):
        with pytest.raises(ValidationError):
            Settings(_env_file=None)
