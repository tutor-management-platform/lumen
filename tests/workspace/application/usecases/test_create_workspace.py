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
    async def test_stores_an_active_workspace(self, use_case, workspace_repo, tutor_id):
        created = await use_case.execute(tutor_id, CreateWorkspaceCommand(name="Math"))

        assert created.tutor_id == tutor_id
        assert created.name == "Math"
        assert created.status is WorkspaceStatus.ACTIVE
        workspace_repo.create.assert_awaited_once_with(created)

    async def test_keeps_the_optional_fields(self, use_case, tutor_id):
        command = CreateWorkspaceCommand(
            name="Math", description="Evening group", lesson_price=PRICE
        )

        created = await use_case.execute(tutor_id, command)

        assert created.description == "Evening group"
        assert created.lesson_price == PRICE

    async def test_leaves_a_missing_price_empty(self, use_case, tutor_id):
        created = await use_case.execute(tutor_id, CreateWorkspaceCommand(name="Math"))

        assert created.lesson_price is None
        assert created.description is None

    @pytest.mark.parametrize("name", ["", "   ", "x" * 256])
    def test_rejects_an_unusable_name(self, name):
        with pytest.raises(ValueError, match="name"):
            CreateWorkspaceCommand(name=name)
