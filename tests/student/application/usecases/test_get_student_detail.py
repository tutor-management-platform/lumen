import pytest

from lumen.core.errors import AccessDeniedError, ResourceNotFoundError
from lumen.shared.domain.ids import TutorStudentId, UserId
from lumen.student.application.usecases import GetStudentDetailUseCase


@pytest.fixture
def use_case(tutor_student_repo, identity_query_service) -> GetStudentDetailUseCase:
    return GetStudentDetailUseCase(tutor_student_repo, identity_query_service)


@pytest.fixture
def tutor_student_repo(tutor_student_repo, tutor_student):
    tutor_student_repo.get_by_id.return_value = tutor_student
    return tutor_student_repo


class TestGetStudentDetail:
    async def test_returns_the_entry_with_its_student(self, use_case, tutor_student, tutor_id):
        result = await use_case.execute(tutor_id, tutor_student.id)

        assert result.entry == tutor_student
        assert result.student.full_name == "John Doe"

    async def test_rejects_an_unknown_entry(self, use_case, tutor_student_repo, tutor_id):
        tutor_student_repo.get_by_id.return_value = None

        with pytest.raises(ResourceNotFoundError):
            await use_case.execute(tutor_id, TutorStudentId(UserId(tutor_id)))

    async def test_rejects_another_tutors_entry(self, use_case, tutor_student, other_tutor_id):
        with pytest.raises(AccessDeniedError):
            await use_case.execute(other_tutor_id, tutor_student.id)

    async def test_rejects_an_entry_whose_user_is_gone(
        self, use_case, identity_query_service, tutor_student, tutor_id
    ):
        identity_query_service.get_by_id.return_value = None

        with pytest.raises(ResourceNotFoundError, match="User"):
            await use_case.execute(tutor_id, tutor_student.id)
