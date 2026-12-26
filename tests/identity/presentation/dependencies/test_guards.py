from uuid import uuid4

import pytest
from starlette.requests import Request

from lumen.core.config import get_settings
from lumen.identity.application.ports import AccessClaims
from lumen.identity.domain.user import Role
from lumen.identity.presentation.dependencies.adapters import get_token_service
from lumen.identity.presentation.dependencies.guards import (
    get_current_student_id,
    get_current_tutor_id,
    get_current_user_id,
    user_rate_limit_key,
)
from lumen.shared.domain.ids import UserId
from lumen.shared.errors import AccessDeniedError


class TestCurrentIds:
    @pytest.fixture
    def user_id(self) -> UserId:
        return UserId(uuid4())

    class TestGetCurrentUserId:
        # GIVEN a token of a tutor or a student
        # WHEN the id of the current user is requested
        # THEN the id from the token is returned for both roles
        @pytest.mark.parametrize("role", list(Role))
        def test_accepts_any_role(self, user_id, role):
            assert get_current_user_id(AccessClaims(user_id=user_id, role=role)) == user_id

    class TestGetCurrentTutorId:
        # GIVEN a token of a tutor
        # WHEN the id of the current tutor is requested
        # THEN the id from the token is returned
        def test_returns_the_id_of_a_tutor(self, user_id):
            claims = AccessClaims(user_id=user_id, role=Role.TUTOR)

            assert get_current_tutor_id(claims) == user_id

        # GIVEN a token of a student
        # WHEN the id of the current tutor is requested
        # THEN access is denied
        def test_rejects_a_student(self, user_id):
            claims = AccessClaims(user_id=user_id, role=Role.STUDENT)

            with pytest.raises(AccessDeniedError):
                get_current_tutor_id(claims)

    class TestGetCurrentStudentId:
        # GIVEN a token of a student
        # WHEN the id of the current student is requested
        # THEN the id from the token is returned
        def test_returns_the_id_of_a_student(self, user_id):
            claims = AccessClaims(user_id=user_id, role=Role.STUDENT)

            assert get_current_student_id(claims) == user_id

        # GIVEN a token of a tutor
        # WHEN the id of the current student is requested
        # THEN access is denied
        def test_rejects_a_tutor(self, user_id):
            claims = AccessClaims(user_id=user_id, role=Role.TUTOR)

            with pytest.raises(AccessDeniedError):
                get_current_student_id(claims)


def request_with(headers: dict[str, str] | None = None) -> Request:
    raw = [(key.lower().encode(), value.encode()) for key, value in (headers or {}).items()]
    return Request({"type": "http", "headers": raw, "client": ("203.0.113.7", 5000)})


class TestUserRateLimitKey:
    @pytest.fixture
    def token_of(self, settings):
        get_settings.cache_clear()
        service = get_token_service(settings)
        yield lambda user_id: service.create_access_token(user_id, "ada@lumen.io", Role.TUTOR)
        get_settings.cache_clear()

    # GIVEN a request with an access token in the header
    # WHEN the key for the rate limit is built
    # THEN it is the id of the user
    def test_keys_by_the_user_in_the_bearer_token(self, token_of):
        user_id = UserId(uuid4())

        key = user_rate_limit_key(request_with({"Authorization": f"Bearer {token_of(user_id)}"}))

        assert key == f"user:{user_id}"

    # GIVEN a request with an access token in the cookie
    # WHEN the key for the rate limit is built
    # THEN it is the id of the user
    def test_keys_by_the_user_in_the_cookie(self, token_of):
        user_id = UserId(uuid4())

        key = user_rate_limit_key(request_with({"Cookie": f"access_token={token_of(user_id)}"}))

        assert key == f"user:{user_id}"

    # GIVEN a request with the token of one user in the header and of another in the cookie
    # WHEN the key for the rate limit is built
    # THEN it is the id of the user from the header
    def test_the_header_wins_over_the_cookie(self, token_of):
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

    # GIVEN a request without a token
    # WHEN the key for the rate limit is built
    # THEN it is the address of the client
    def test_falls_back_to_the_client_address_without_a_token(self, token_of):
        assert user_rate_limit_key(request_with()) == "203.0.113.7"

    # GIVEN a request with a token that is not valid
    # WHEN the key for the rate limit is built
    # THEN it is the address of the client
    def test_falls_back_to_the_client_address_for_a_bad_token(self, token_of):
        assert (
            user_rate_limit_key(request_with({"Authorization": "Bearer nonsense"})) == "203.0.113.7"
        )
