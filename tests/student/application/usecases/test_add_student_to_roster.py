import pytest

from lumen.core.errors import (
    InvalidInputError,
    ResourceAlreadyExistsError,
    ResourceNotFoundError,
)
from lumen.identity.domain.enums import Role
from lumen.student.application.dto import AddStudentCommand
from lumen.student.application.usecases import AddStudentToRosterUseCase
from lumen.student.domain.enums import StudentStatus


@pytest.fixture
def use_case(uow, tutor_student_repo, identity_query_service) -> AddStudentToRosterUseCase:
    return AddStudentToRosterUseCase(uow, tutor_student_repo, identity_query_service)


class TestAddStudentToRoster:
    async def test_stores_an_active_pairing(
        self, use_case, tutor_student_repo, tutor_id, student_id
    ):
        result = await use_case.execute(tutor_id, AddStudentCommand(student_id=student_id))

        assert result.entry.tutor_id == tutor_id
        assert result.entry.student_id == student_id
        assert result.entry.status is StudentStatus.ACTIVE
        tutor_student_repo.create.assert_awaited_once_with(result.entry)

    async def test_returns_the_student_alongside_the_entry(self, use_case, tutor_id, student_id):
        result = await use_case.execute(tutor_id, AddStudentCommand(student_id=student_id))

        assert result.student.full_name == "John Doe"
        assert result.student.email == "john@lumen.io"

    async def test_resolves_by_email(self, use_case, identity_query_service, tutor_id):
        await use_case.execute(tutor_id, AddStudentCommand(email="john@lumen.io"))

        identity_query_service.get_by_email.assert_awaited_once_with("john@lumen.io")
        identity_query_service.get_by_id.assert_not_awaited()

    async def test_prefers_the_id_when_both_are_given(
        self, use_case, identity_query_service, tutor_id, student_id
    ):
        await use_case.execute(
            tutor_id, AddStudentCommand(student_id=student_id, email="john@lumen.io")
        )

        identity_query_service.get_by_id.assert_awaited_once_with(student_id)
        identity_query_service.get_by_email.assert_not_awaited()

    async def test_rejects_an_empty_command(self, use_case, tutor_student_repo, tutor_id):
        with pytest.raises(InvalidInputError, match="studentId or email"):
            await use_case.execute(tutor_id, AddStudentCommand())

        tutor_student_repo.create.assert_not_awaited()

    @pytest.mark.parametrize("field", ["student_id", "email"])
    async def test_rejects_an_unknown_user(
        self, use_case, identity_query_service, tutor_id, student_id, field
    ):
        identity_query_service.get_by_id.return_value = None
        identity_query_service.get_by_email.return_value = None
        command = AddStudentCommand(**{field: student_id if field == "student_id" else "a@b.io"})

        with pytest.raises(ResourceNotFoundError):
            await use_case.execute(tutor_id, command)

    async def test_rejects_a_user_who_is_not_a_student(
        self, use_case, identity_query_service, make_summary, tutor_id, student_id
    ):
        identity_query_service.get_by_id.return_value = make_summary(id=student_id, role=Role.TUTOR)

        with pytest.raises(InvalidInputError, match="not a student"):
            await use_case.execute(tutor_id, AddStudentCommand(student_id=student_id))

    async def test_rejects_adding_yourself(
        self, use_case, identity_query_service, make_summary, tutor_id
    ):
        identity_query_service.get_by_id.return_value = make_summary(id=tutor_id)

        with pytest.raises(InvalidInputError, match="yourself"):
            await use_case.execute(tutor_id, AddStudentCommand(student_id=tutor_id))

    async def test_rejects_a_student_already_on_the_roster(
        self, use_case, tutor_student_repo, tutor_id, student_id
    ):
        tutor_student_repo.exists.return_value = True

        with pytest.raises(ResourceAlreadyExistsError):
            await use_case.execute(tutor_id, AddStudentCommand(student_id=student_id))

        tutor_student_repo.create.assert_not_awaited()
