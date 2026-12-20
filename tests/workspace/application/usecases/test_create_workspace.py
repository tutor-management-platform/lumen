from decimal import Decimal

import pytest

from lumen.shared.domain.value_objects import Money
from lumen.workspace.application.dto import CreateWorkspaceCommand
from lumen.workspace.application.usecases import CreateWorkspaceUseCase
from lumen.workspace.domain.enums import WorkspaceStatus

PRICE = Money(amount=Decimal("150.00"), currency="PLN")


@pytest.fixture
def use_case(uow, workspace_repo) -> CreateWorkspaceUseCase:
    return CreateWorkspaceUseCase(uow, workspace_repo)


class TestCreateWorkspace:
    async def test_stores_and_commits_an_active_workspace_with_every_field(
        self, use_case, uow, workspace_repo, tutor_id
    ):
        command = CreateWorkspaceCommand(
            name="Math", description="Evening group", lesson_price=PRICE
        )

        created = await use_case(tutor_id, command)

        assert (
            created.tutor_id,
            created.name,
            created.description,
            created.lesson_price,
            created.status,
        ) == (tutor_id, "Math", "Evening group", PRICE, WorkspaceStatus.ACTIVE)
        workspace_repo.create.assert_awaited_once_with(created)
        uow.commit.assert_awaited_once()
