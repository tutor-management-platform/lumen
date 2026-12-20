import pytest

from lumen.core.errors import ResourceNotFoundError
from lumen.student.application.usecases import GetStudentDetailUseCase


@pytest.fixture
def use_case(tutor_student_repo, user_repo) -> GetStudentDetailUseCase:
    return GetStudentDetailUseCase(tutor_student_repo, user_repo)


@pytest.fixture
def tutor_student_repo(tutor_student_repo, tutor_student):
    tutor_student_repo.get_by_id.return_value = tutor_student
    return tutor_student_repo


class TestGetStudentDetail:
    async def test_returns_the_entry_with_its_student(self, use_case, tutor_student, tutor_id):
        result = await use_case(tutor_id, tutor_student.id)

        assert (result.entry, result.student.full_name) == (tutor_student, "John Doe")

    @pytest.mark.parametrize("owner", ["missing", "foreign"])
    async def test_hides_an_entry_that_is_missing_or_foreign(
        self, use_case, tutor_student_repo, tutor_student, tutor_id, other_tutor_id, owner
    ):
        if owner == "missing":
            tutor_student_repo.get_by_id.return_value = None

        with pytest.raises(ResourceNotFoundError):
            await use_case(tutor_id if owner == "missing" else other_tutor_id, tutor_student.id)

    async def test_rejects_an_entry_whose_user_is_gone(
        self, use_case, user_repo, tutor_student, tutor_id
    ):
        user_repo.get_by_id.return_value = None

        with pytest.raises(ResourceNotFoundError, match="User"):
            await use_case(tutor_id, tutor_student.id)
