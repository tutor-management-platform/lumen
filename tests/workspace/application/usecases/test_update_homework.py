from datetime import UTC, datetime

import pytest

from lumen.core.errors import ResourceNotFoundError
from lumen.workspace.application.dto.homework import UpdateHomeworkCommand
from lumen.workspace.application.usecases.update_homework import UpdateHomeworkUseCase
from lumen.workspace.domain.enums.homework_status import HomeworkStatus


@pytest.fixture
def use_case(homework_repo, workspace_repo, uow) -> UpdateHomeworkUseCase:
    return UpdateHomeworkUseCase(homework_repo, workspace_repo, uow)


class TestUpdateHomework:
    async def test_changes_only_the_given_fields(
        self, use_case, homework_repo, uow, homework, tutor_id
    ):
        due = datetime(2026, 12, 1, 9, 0, tzinfo=UTC)

        await use_case(
            tutor_id,
            homework.id,
            UpdateHomeworkCommand(
                title="Irregular verbs", due_date=due, status=HomeworkStatus.COMPLETED
            ),
        )

        assert (homework.title, homework.description, homework.due_date, homework.status) == (
            "Irregular verbs",
            "Solve equations",
            due,
            HomeworkStatus.COMPLETED,
        )
        homework_repo.update.assert_awaited_once_with(homework)
        uow.commit.assert_awaited_once()

    @pytest.mark.parametrize("owner", ["missing", "foreign"])
    async def test_hides_a_homework_the_tutor_does_not_own(
        self, use_case, homework_repo, uow, homework, tutor_id, other_tutor_id, owner
    ):
        if owner == "missing":
            homework_repo.get_by_id.return_value = None
        caller = tutor_id if owner == "missing" else other_tutor_id

        with pytest.raises(ResourceNotFoundError):
            await use_case(caller, homework.id, UpdateHomeworkCommand(title="Irregular verbs"))

        assert homework.title == "Math Homework"
        homework_repo.update.assert_not_awaited()
        uow.commit.assert_not_awaited()
