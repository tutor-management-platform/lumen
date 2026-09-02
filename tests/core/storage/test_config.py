import pytest
from pydantic import ValidationError

from lumen.core.config import Settings

BASE = {
    "postgres_db": "lumen",
    "postgres_user": "lumen",
    "postgres_password": "s3cr3t",
    "jwt_secret": "jwt-secret-long-enough-for-hs256-x",
    "session_secret": "session-secret-long-enough-for-signing",
    "google_client_id": "client-id",
    "google_client_secret": "client-secret",
    "oauth_token_encryption_key": "SNdLUf62447iFOPdMpivf3hxftozC0oCTYk7F-sboCI=",
    "s3_access_key_id": "key",
    "s3_secret_access_key": "secret",
    "s3_bucket": "lumen",
}


def build(**overrides) -> Settings:
    return Settings(_env_file=None, **(BASE | overrides))


@pytest.mark.parametrize("missing", ["s3_access_key_id", "s3_secret_access_key", "s3_bucket"])
def test_refuses_to_build_without_a_required_storage_setting(monkeypatch, missing):
    monkeypatch.delenv(missing.upper(), raising=False)
    values = {key: value for key, value in BASE.items() if key != missing}

    with pytest.raises(ValidationError) as error:
        Settings(_env_file=None, **values)

    assert missing in str(error.value)


def test_no_endpoint_means_hosted_storage():
    assert build().s3_endpoint_url is None


def test_an_endpoint_points_at_an_s3_compatible_server():
    assert build(s3_endpoint_url="http://localhost:9000").s3_endpoint_url == "http://localhost:9000"


def test_hides_the_secret_from_a_rendered_settings_object():
    settings = build(s3_secret_access_key="super-secret-value")

    assert "super-secret-value" not in repr(settings)
    assert "super-secret-value" not in str(settings)
