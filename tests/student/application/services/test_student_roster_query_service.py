import pytest

from lumen.student.application.services import StudentRosterQueryService


@pytest.fixture
def service(tutor_student_repo) -> StudentRosterQueryService:
    return StudentRosterQueryService(tutor_student_repo)


class TestExistsInRoster:
    async def test_reports_a_stored_pairing(
        self, service, tutor_student_repo, tutor_id, student_id
    ):
        tutor_student_repo.exists.return_value = True

        assert await service.exists_in_roster(tutor_id, student_id) is True
        tutor_student_repo.exists.assert_awaited_once_with(tutor_id, student_id)

    async def test_reports_an_unknown_pairing(self, service, tutor_id, student_id):
        assert await service.exists_in_roster(tutor_id, student_id) is False
