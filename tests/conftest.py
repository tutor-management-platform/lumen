import pytest

from lumen.core.config import Settings

TEST_ENV = {
    "POSTGRES_DB": "lumen",
    "POSTGRES_USER": "lumen",
    "POSTGRES_PASSWORD": "s3cr3t",
    "JWT_SECRET": "jwt-secret-long-enough-for-hs256-x",
    "GOOGLE_CLIENT_ID": "client-id",
    "GOOGLE_CLIENT_SECRET": "client-secret",
    "OAUTH_TOKEN_ENCRYPTION_KEY": "encryption-key",
}


@pytest.fixture
def test_env() -> dict[str, str]:
    return TEST_ENV


@pytest.fixture
def settings(monkeypatch) -> Settings:
    for key, value in TEST_ENV.items():
        monkeypatch.setenv(key, value)
    return Settings(_env_file=None)
