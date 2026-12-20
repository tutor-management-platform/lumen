from decimal import Decimal

import pytest

from lumen.core.errors import ResourceNotFoundError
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
        command = UpdateStudentCommand(notes="Prefers evenings", custom_lesson_price=PRICE)

        await use_case(tutor_id, tutor_student.id, command)

        assert (tutor_student.notes, tutor_student.custom_lesson_price) == (
            "Prefers evenings",
            PRICE,
        )
        tutor_student_repo.update.assert_awaited_once_with(tutor_student)

    async def test_clears_the_fields_left_out(self, use_case, tutor_student, tutor_id):
        tutor_student.update(notes="Prefers evenings", custom_lesson_price=PRICE)

        await use_case(tutor_id, tutor_student.id, UpdateStudentCommand())

        assert (tutor_student.notes, tutor_student.custom_lesson_price) == (None, None)

    @pytest.mark.parametrize("owner", ["missing", "foreign"])
    async def test_hides_an_entry_that_is_missing_or_foreign(
        self, use_case, tutor_student_repo, tutor_student, tutor_id, other_tutor_id, owner
    ):
        if owner == "missing":
            tutor_student_repo.get_by_id.return_value = None

        with pytest.raises(ResourceNotFoundError):
            await use_case(
                tutor_id if owner == "missing" else other_tutor_id,
                tutor_student.id,
                UpdateStudentCommand(),
            )

        tutor_student_repo.update.assert_not_awaited()
