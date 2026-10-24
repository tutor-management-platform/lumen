from unittest.mock import AsyncMock
from uuid import uuid4

import pytest

from lumen.core.errors import AccessDeniedError, ResourceNotFoundError
from lumen.identity.domain.enums import Role
from lumen.identity.domain.interfaces.security import AccessClaims
from lumen.shared.domain.ids import WorkspaceMembershipId
from lumen.workspace.application.dto import StudentHomework
from lumen.workspace.application.usecases.get_readable_homework import GetReadableHomeworkUseCase


@pytest.fixture
def student_homework(homework, tutor_id) -> StudentHomework:
    return StudentHomework(
        homework=homework, tutor_id=tutor_id, membership_id=WorkspaceMembershipId(uuid4())
    )


@pytest.fixture
def get_student_homework(student_homework) -> AsyncMock:
    return AsyncMock(return_value=student_homework)


@pytest.fixture
def use_case(get_owned_homework, get_student_homework) -> GetReadableHomeworkUseCase:
    return GetReadableHomeworkUseCase(get_owned_homework, get_student_homework)


async def test_lets_the_tutor_read_their_homework(
    use_case, get_student_homework, tutor_claims, homework, tutor_id
):
    access = await use_case(tutor_claims, homework.id)

    assert (access.homework, access.tutor_id) == (homework, tutor_id)
    get_student_homework.assert_not_awaited()


async def test_lets_a_student_read_the_homework_of_their_workspace(
    use_case, get_owned_homework, student_homework, homework, student_id
):
    claims = AccessClaims(user_id=student_id, role=Role.STUDENT)

    assert await use_case(claims, homework.id) == student_homework
    get_owned_homework.assert_not_awaited()


async def test_hides_the_homework_from_a_student_outside_the_workspace(
    use_case, get_student_homework, homework, other_student_id
):
    get_student_homework.side_effect = ResourceNotFoundError("Homework", homework.id)
    claims = AccessClaims(user_id=other_student_id, role=Role.STUDENT)

    with pytest.raises(ResourceNotFoundError):
        await use_case(claims, homework.id)


async def test_refuses_a_role_with_no_reading_rule(use_case, homework, tutor_id):
    claims = AccessClaims.model_construct(user_id=tutor_id, role="ADMIN")

    with pytest.raises(AccessDeniedError):
        await use_case(claims, homework.id)
