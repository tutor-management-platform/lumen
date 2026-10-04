from uuid import uuid4

import pytest

from lumen.core.errors import AccessDeniedError
from lumen.identity.domain.enums import Role
from lumen.identity.domain.interfaces.security import AccessClaims
from lumen.identity.presentation.api.dependencies import (
    get_current_student_id,
    get_current_tutor_id,
    get_current_user_id,
)
from lumen.shared.domain.ids import UserId


@pytest.fixture
def user_id() -> UserId:
    return UserId(uuid4())


class TestGetCurrentUserId:
    @pytest.mark.parametrize("role", list(Role))
    def test_accepts_any_role(self, user_id, role):
        assert get_current_user_id(AccessClaims(user_id=user_id, role=role)) == user_id


class TestGetCurrentTutorId:
    def test_returns_the_id_of_a_tutor(self, user_id):
        claims = AccessClaims(user_id=user_id, role=Role.TUTOR)

        assert get_current_tutor_id(claims) == user_id

    def test_rejects_a_student(self, user_id):
        claims = AccessClaims(user_id=user_id, role=Role.STUDENT)

        with pytest.raises(AccessDeniedError):
            get_current_tutor_id(claims)


class TestGetCurrentStudentId:
    def test_returns_the_id_of_a_student(self, user_id):
        claims = AccessClaims(user_id=user_id, role=Role.STUDENT)

        assert get_current_student_id(claims) == user_id

    def test_rejects_a_tutor(self, user_id):
        claims = AccessClaims(user_id=user_id, role=Role.TUTOR)

        with pytest.raises(AccessDeniedError):
            get_current_student_id(claims)
