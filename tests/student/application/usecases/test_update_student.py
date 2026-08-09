from decimal import Decimal

import pytest

from lumen.core.errors import AccessDeniedError, ResourceNotFoundError
from lumen.shared.domain.value_objects import Money
from lumen.student.application.dto import UpdateStudentCommand
from lumen.student.application.usecases import UpdateStudentUseCase

PRICE = Money(amount=Decimal("120.00"), currency="PLN")


@pytest.fixture
def use_case(uow, tutor_student_repo) -> UpdateStudentUseCase:
    return UpdateStudentUseCase(uow, tutor_student_repo)


@pytest.fixture
def tutor_student_repo(tutor_student_repo, tutor_student):
    tutor_student_repo.get_by_id.return_value = tutor_student
    return tutor_student_repo


class TestUpdateStudent:
    async def test_writes_the_notes_and_price(
        self, use_case, tutor_student_repo, tutor_student, tutor_id
    ):
        command = UpdateStudentCommand(notes="Prefers evenings", custom_price=PRICE)

        await use_case.execute(tutor_id, tutor_student.id, command)

        assert tutor_student.notes == "Prefers evenings"
        assert tutor_student.custom_price == PRICE
        tutor_student_repo.update.assert_awaited_once_with(tutor_student)

    async def test_clears_the_fields_left_out(self, use_case, tutor_student, tutor_id):
        tutor_student.update(notes="Prefers evenings", custom_price=PRICE)

        await use_case.execute(tutor_id, tutor_student.id, UpdateStudentCommand())

        assert tutor_student.notes is None
        assert tutor_student.custom_price is None

    async def test_leaves_the_status_alone(self, use_case, tutor_student, tutor_id):
        tutor_student.archive()

        await use_case.execute(tutor_id, tutor_student.id, UpdateStudentCommand(notes="x"))

        assert not tutor_student.is_active

    async def test_rejects_an_unknown_entry(
        self, use_case, tutor_student_repo, tutor_student, tutor_id
    ):
        tutor_student_repo.get_by_id.return_value = None

        with pytest.raises(ResourceNotFoundError):
            await use_case.execute(tutor_id, tutor_student.id, UpdateStudentCommand())

        tutor_student_repo.update.assert_not_awaited()

    async def test_rejects_another_tutors_entry(
        self, use_case, tutor_student_repo, tutor_student, other_tutor_id
    ):
        with pytest.raises(AccessDeniedError):
            await use_case.execute(other_tutor_id, tutor_student.id, UpdateStudentCommand())

        tutor_student_repo.update.assert_not_awaited()

    def test_rejects_oversized_notes(self):
        with pytest.raises(ValueError, match="notes"):
            UpdateStudentCommand(notes="x" * 10_001)
