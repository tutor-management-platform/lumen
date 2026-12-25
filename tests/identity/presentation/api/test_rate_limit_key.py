from uuid import uuid4

import pytest
from starlette.requests import Request

from lumen.core.config import get_settings
from lumen.identity.domain.user import Role
from lumen.identity.presentation.dependencies.adapters import get_token_service
from lumen.identity.presentation.dependencies.guards import user_rate_limit_key
from lumen.shared.domain.ids import UserId


@pytest.fixture
def token_of(settings):
    get_settings.cache_clear()
    service = get_token_service(settings)
    yield lambda user_id: service.create_access_token(user_id, "ada@lumen.io", Role.TUTOR)
    get_settings.cache_clear()


def request_with(headers: dict[str, str] | None = None) -> Request:
    raw = [(key.lower().encode(), value.encode()) for key, value in (headers or {}).items()]
    return Request({"type": "http", "headers": raw, "client": ("203.0.113.7", 5000)})


def test_keys_by_the_user_in_the_bearer_token(token_of):
    user_id = UserId(uuid4())

    key = user_rate_limit_key(request_with({"Authorization": f"Bearer {token_of(user_id)}"}))

    assert key == f"user:{user_id}"


def test_keys_by_the_user_in_the_cookie(token_of):
    user_id = UserId(uuid4())

    key = user_rate_limit_key(request_with({"Cookie": f"access_token={token_of(user_id)}"}))

    assert key == f"user:{user_id}"


def test_the_header_wins_over_the_cookie(token_of):
    header_user, cookie_user = UserId(uuid4()), UserId(uuid4())

    key = user_rate_limit_key(
        request_with(
            {
                "Authorization": f"Bearer {token_of(header_user)}",
                "Cookie": f"access_token={token_of(cookie_user)}",
            }
        )
    )

    assert key == f"user:{header_user}"


def test_falls_back_to_the_client_address_without_a_token(token_of):
    assert user_rate_limit_key(request_with()) == "203.0.113.7"


def test_falls_back_to_the_client_address_for_a_bad_token(token_of):
    assert user_rate_limit_key(request_with({"Authorization": "Bearer nonsense"})) == "203.0.113.7"
