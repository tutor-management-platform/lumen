import pytest
from pydantic import ValidationError

from lumen.core.config import Settings

from .conftest import SETTINGS_BASE, build_settings


def test_refuses_to_build_without_a_bucket(monkeypatch):
    monkeypatch.delenv("S3_BUCKET", raising=False)
    values = {key: value for key, value in SETTINGS_BASE.items() if key != "s3_bucket"}

    with pytest.raises(ValidationError) as error:
        Settings(_env_file=None, **values)

    assert "s3_bucket" in str(error.value)


# Deployment has no long-lived key: the instance role hands out temporary
# credentials through the metadata service, and botocore finds them itself.
@pytest.mark.parametrize("absent", ["s3_access_key_id", "s3_secret_access_key"])
def test_credentials_are_optional_so_a_role_can_supply_them(monkeypatch, absent):
    monkeypatch.delenv(absent.upper(), raising=False)
    values = {key: value for key, value in SETTINGS_BASE.items() if key != absent}

    assert getattr(Settings(_env_file=None, **values), absent) is None


# An env file carries "S3_ACCESS_KEY_ID=" as an empty string, and botocore reads a
# blank key as an explicitly supplied one, then fails on the missing secret.
@pytest.mark.parametrize("blank", ["s3_endpoint_url", "s3_access_key_id", "s3_secret_access_key"])
def test_a_blank_value_counts_as_unset(blank):
    assert getattr(build_settings(**{blank: ""}), blank) is None


def test_no_endpoint_means_hosted_storage():
    assert build_settings().s3_endpoint_url is None


def test_an_endpoint_points_at_an_s3_compatible_server():
    assert (
        build_settings(s3_endpoint_url="http://localhost:9000").s3_endpoint_url
        == "http://localhost:9000"
    )


def test_hides_the_secret_from_a_rendered_settings_object():
    settings = build_settings(s3_secret_access_key="super-secret-value")

    assert "super-secret-value" not in repr(settings)
    assert "super-secret-value" not in str(settings)
