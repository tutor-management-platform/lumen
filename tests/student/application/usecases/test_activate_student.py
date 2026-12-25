import pytest

from lumen.core.errors import InvalidStateError, ResourceNotFoundError
from lumen.student.application.students import ActivateStudentUseCase
from lumen.student.domain.student import StudentStatus


@pytest.fixture
def use_case(uow, tutor_student_repo) -> ActivateStudentUseCase:
    return ActivateStudentUseCase(uow, tutor_student_repo)


@pytest.fixture
def tutor_student_repo(tutor_student_repo, tutor_student):
    tutor_student.archive()
    tutor_student_repo.get_by_id.return_value = tutor_student
    return tutor_student_repo


class TestActivateStudent:
    async def test_activates_an_archived_entry(
        self, use_case, tutor_student_repo, tutor_student, tutor_id
    ):
        await use_case(tutor_id, tutor_student.id)

        assert tutor_student.status is StudentStatus.ACTIVE
        tutor_student_repo.update.assert_awaited_once_with(tutor_student)

    async def test_rejects_an_already_active_entry(
        self, use_case, tutor_student_repo, tutor_student, tutor_id
    ):
        tutor_student.activate()

        with pytest.raises(InvalidStateError):
            await use_case(tutor_id, tutor_student.id)

        tutor_student_repo.update.assert_not_awaited()

    @pytest.mark.parametrize("owner", ["missing", "foreign"])
    async def test_hides_an_entry_that_is_missing_or_foreign(
        self, use_case, tutor_student_repo, tutor_student, tutor_id, other_tutor_id, owner
    ):
        if owner == "missing":
            tutor_student_repo.get_by_id.return_value = None

        with pytest.raises(ResourceNotFoundError):
            await use_case(tutor_id if owner == "missing" else other_tutor_id, tutor_student.id)

        tutor_student_repo.update.assert_not_awaited()
