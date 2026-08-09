import pytest

from lumen.core.errors import AccessDeniedError, InvalidStateError, ResourceNotFoundError
from lumen.student.application.usecases import ArchiveStudentUseCase
from lumen.student.domain.enums import StudentStatus


@pytest.fixture
def use_case(uow, tutor_student_repo) -> ArchiveStudentUseCase:
    return ArchiveStudentUseCase(uow, tutor_student_repo)


@pytest.fixture
def tutor_student_repo(tutor_student_repo, tutor_student):
    tutor_student_repo.get_by_id.return_value = tutor_student
    return tutor_student_repo


class TestArchiveStudent:
    async def test_archives_an_active_entry(
        self, use_case, tutor_student_repo, tutor_student, tutor_id
    ):
        await use_case.execute(tutor_id, tutor_student.id)

        assert tutor_student.status is StudentStatus.ARCHIVED
        tutor_student_repo.update.assert_awaited_once_with(tutor_student)

    async def test_rejects_an_already_archived_entry(self, use_case, tutor_student, tutor_id):
        tutor_student.archive()

        with pytest.raises(InvalidStateError):
            await use_case.execute(tutor_id, tutor_student.id)

    async def test_rejects_an_unknown_entry(
        self, use_case, tutor_student_repo, tutor_student, tutor_id
    ):
        tutor_student_repo.get_by_id.return_value = None

        with pytest.raises(ResourceNotFoundError):
            await use_case.execute(tutor_id, tutor_student.id)

        tutor_student_repo.update.assert_not_awaited()

    async def test_rejects_another_tutors_entry(
        self, use_case, tutor_student_repo, tutor_student, other_tutor_id
    ):
        with pytest.raises(AccessDeniedError):
            await use_case.execute(other_tutor_id, tutor_student.id)

        tutor_student_repo.update.assert_not_awaited()
