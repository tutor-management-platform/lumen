import pytest

from lumen.core.schemas.pagination import PageRequest
from lumen.student.application.usecases import GetStudentDirectoryUseCase
from lumen.student.domain.enums import StudentStatus


@pytest.fixture
def use_case(tutor_student_repo, identity_query_service) -> GetStudentDirectoryUseCase:
    return GetStudentDirectoryUseCase(tutor_student_repo, identity_query_service)


@pytest.fixture
def page() -> PageRequest:
    return PageRequest(page=0, size=20)


class TestGetStudentDirectory:
    async def test_pairs_each_entry_with_its_student(
        self, use_case, tutor_student_repo, tutor_student, tutor_id, page
    ):
        tutor_student_repo.list_by_tutor.return_value = [tutor_student]
        tutor_student_repo.count_by_tutor.return_value = 1

        result = await use_case.execute(tutor_id, None, page)

        assert len(result.content) == 1
        assert result.content[0].entry == tutor_student
        assert result.content[0].student.full_name == "John Doe"

    async def test_reports_the_total_from_the_repository(
        self, use_case, tutor_student_repo, tutor_student, tutor_id, page
    ):
        tutor_student_repo.list_by_tutor.return_value = [tutor_student]
        tutor_student_repo.count_by_tutor.return_value = 42

        result = await use_case.execute(tutor_id, None, page)

        assert result.total_elements == 42
        assert result.total_pages == 3

    async def test_skips_the_identity_lookup_when_empty(
        self, use_case, tutor_student_repo, identity_query_service, tutor_id, page
    ):
        tutor_student_repo.list_by_tutor.return_value = []
        tutor_student_repo.count_by_tutor.return_value = 0

        result = await use_case.execute(tutor_id, None, page)

        assert result.content == []
        identity_query_service.get_by_ids.assert_not_awaited()

    async def test_drops_an_entry_whose_user_is_gone(
        self, use_case, tutor_student_repo, identity_query_service, tutor_student, tutor_id, page
    ):
        tutor_student_repo.list_by_tutor.return_value = [tutor_student]
        tutor_student_repo.count_by_tutor.return_value = 1
        identity_query_service.get_by_ids.return_value = []

        result = await use_case.execute(tutor_id, None, page)

        assert result.content == []
        assert result.total_elements == 1

    async def test_passes_the_status_filter_down(
        self, use_case, tutor_student_repo, tutor_id, page
    ):
        tutor_student_repo.list_by_tutor.return_value = []
        tutor_student_repo.count_by_tutor.return_value = 0

        await use_case.execute(tutor_id, StudentStatus.ARCHIVED, page)

        tutor_student_repo.count_by_tutor.assert_awaited_once_with(tutor_id, StudentStatus.ARCHIVED)
        tutor_student_repo.list_by_tutor.assert_awaited_once_with(
            tutor_id, StudentStatus.ARCHIVED, 20, 0
        )

    async def test_translates_the_page_into_a_window(self, use_case, tutor_student_repo, tutor_id):
        tutor_student_repo.list_by_tutor.return_value = []
        tutor_student_repo.count_by_tutor.return_value = 0

        await use_case.execute(tutor_id, None, PageRequest(page=2, size=5))

        tutor_student_repo.list_by_tutor.assert_awaited_once_with(tutor_id, None, 5, 10)

    async def test_looks_the_students_up_in_one_call(
        self,
        use_case,
        tutor_student_repo,
        identity_query_service,
        tutor_student,
        tutor_id,
        other_student_id,
        page,
    ):
        other = tutor_student.model_copy(update={"student_id": other_student_id})
        tutor_student_repo.list_by_tutor.return_value = [tutor_student, other]
        tutor_student_repo.count_by_tutor.return_value = 2

        await use_case.execute(tutor_id, None, page)

        identity_query_service.get_by_ids.assert_awaited_once_with(
            [tutor_student.student_id, other.student_id]
        )
