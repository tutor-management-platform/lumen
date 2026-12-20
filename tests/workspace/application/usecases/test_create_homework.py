from datetime import UTC, datetime

import pytest

from lumen.core.errors import ResourceNotFoundError
from lumen.workspace.application.dto.homework import CreateHomeworkCommand
from lumen.workspace.application.usecases.create_homework import CreateHomeworkUseCase
from lumen.workspace.domain.enums.homework_status import HomeworkStatus


@pytest.fixture
def use_case(homework_repo, workspace_repo, uow) -> CreateHomeworkUseCase:
    return CreateHomeworkUseCase(homework_repo, workspace_repo, uow)


@pytest.fixture
def command(workspace) -> CreateHomeworkCommand:
    return CreateHomeworkCommand(
        workspace_id=workspace.id,
        title="Past simple",
        description="Exercises 1-5",
        due_date=datetime(2026, 11, 20, 18, 0, tzinfo=UTC),
    )


class TestCreateHomework:
    async def test_saves_the_homework_in_the_workspace(
        self, use_case, homework_repo, uow, command, workspace, tutor_id
    ):
        homework = await use_case(tutor_id, command)

        assert (homework.workspace_id, homework.title, homework.description, homework.status) == (
            workspace.id,
            "Past simple",
            "Exercises 1-5",
            HomeworkStatus.TODO,
        )
        assert homework.due_date == command.due_date
        homework_repo.save.assert_awaited_once_with(homework)
        uow.commit.assert_awaited_once()

    @pytest.mark.parametrize("owner", ["missing", "foreign"])
    async def test_hides_a_workspace_the_tutor_does_not_own(
        self, use_case, homework_repo, workspace_repo, uow, command, tutor_id, other_tutor_id, owner
    ):
        if owner == "missing":
            workspace_repo.get_by_id.return_value = None
        caller = tutor_id if owner == "missing" else other_tutor_id

        with pytest.raises(ResourceNotFoundError):
            await use_case(caller, command)

        homework_repo.save.assert_not_awaited()
        uow.commit.assert_not_awaited()
