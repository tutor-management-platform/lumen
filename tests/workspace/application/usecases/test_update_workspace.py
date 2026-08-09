from decimal import Decimal

import pytest

from lumen.core.errors import AccessDeniedError, ResourceNotFoundError
from lumen.shared.domain.value_objects import Money
from lumen.workspace.application.dto import UpdateWorkspaceCommand
from lumen.workspace.application.usecases import UpdateWorkspaceUseCase
from lumen.workspace.domain.enums import WorkspaceStatus

PRICE = Money(amount=Decimal("150.00"), currency="PLN")


@pytest.fixture
def use_case(uow, workspace_repo) -> UpdateWorkspaceUseCase:
    return UpdateWorkspaceUseCase(uow, workspace_repo)


class TestUpdateWorkspace:
    async def test_writes_every_field_given(self, use_case, workspace_repo, workspace, tutor_id):
        command = UpdateWorkspaceCommand(
            name="Physics", description="Evening group", lesson_price=PRICE
        )

        updated = await use_case.execute(tutor_id, workspace.id, command)

        assert updated.name == "Physics"
        assert updated.description == "Evening group"
        assert updated.lesson_price == PRICE
        workspace_repo.update.assert_awaited_once_with(workspace)

    async def test_keeps_the_fields_left_out(self, use_case, workspace, tutor_id):
        workspace.update(name="Math", description="Morning group", lesson_price=PRICE)

        updated = await use_case.execute(
            tutor_id, workspace.id, UpdateWorkspaceCommand(name="Physics")
        )

        assert updated.name == "Physics"
        assert updated.description == "Morning group"
        assert updated.lesson_price == PRICE

    async def test_bumps_the_update_timestamp(self, use_case, workspace, tutor_id):
        before = workspace.updated_at

        updated = await use_case.execute(
            tutor_id, workspace.id, UpdateWorkspaceCommand(description="Evening group")
        )

        assert updated.updated_at > before

    async def test_leaves_the_status_alone(self, use_case, workspace, tutor_id):
        workspace.archive()

        updated = await use_case.execute(
            tutor_id, workspace.id, UpdateWorkspaceCommand(name="Physics")
        )

        assert updated.status is WorkspaceStatus.ARCHIVED

    async def test_rejects_an_unknown_workspace(
        self, use_case, workspace_repo, workspace, tutor_id
    ):
        workspace_repo.get_by_id.return_value = None

        with pytest.raises(ResourceNotFoundError):
            await use_case.execute(tutor_id, workspace.id, UpdateWorkspaceCommand(name="Physics"))

        workspace_repo.update.assert_not_awaited()

    async def test_rejects_another_tutors_workspace(
        self, use_case, workspace_repo, workspace, other_tutor_id
    ):
        with pytest.raises(AccessDeniedError):
            await use_case.execute(
                other_tutor_id, workspace.id, UpdateWorkspaceCommand(name="Physics")
            )

        workspace_repo.update.assert_not_awaited()

    @pytest.mark.parametrize("name", ["", "   ", "x" * 256])
    def test_rejects_an_unusable_name(self, name):
        with pytest.raises(ValueError, match="name"):
            UpdateWorkspaceCommand(name=name)
