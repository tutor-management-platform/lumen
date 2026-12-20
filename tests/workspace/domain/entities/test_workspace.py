from datetime import UTC, datetime
from decimal import Decimal

import pytest

from lumen.core.errors import InvalidStateError
from lumen.shared.domain.value_objects import Money
from lumen.workspace.domain.entities import Workspace
from lumen.workspace.domain.enums import WorkspaceStatus

PAST = datetime(2020, 1, 1, tzinfo=UTC)

PRICE = Money(amount=Decimal("150.00"), currency="PLN")


class TestCreate:
    def test_starts_active(self, workspace):
        assert workspace.status is WorkspaceStatus.ACTIVE
        assert workspace.is_active

    def test_generates_an_id(self, make_workspace):
        assert make_workspace().id != make_workspace().id

    def test_strips_the_name(self, make_workspace):
        assert make_workspace(name="  Math  ").name == "Math"

    @pytest.mark.parametrize("name", ["", "   ", "x" * 256])
    def test_rejects_an_unusable_name(self, tutor_id, name):
        with pytest.raises(ValueError, match="name"):
            Workspace(tutor_id=tutor_id, name=name)

    def test_leaves_the_optional_fields_empty(self, workspace):
        assert workspace.description is None
        assert workspace.lesson_price is None


class TestUpdate:
    def test_writes_every_field(self, workspace):
        workspace.update(name="Physics", description="Evening group", lesson_price=PRICE)

        assert workspace.name == "Physics"
        assert workspace.description == "Evening group"
        assert workspace.lesson_price == PRICE

    def test_strips_the_new_name(self, workspace):
        workspace.update(name="  Physics  ", description=None, lesson_price=None)

        assert workspace.name == "Physics"

    @pytest.mark.parametrize("name", ["", "   ", "x" * 256])
    def test_rejects_an_unusable_name(self, workspace, name):
        with pytest.raises(ValueError, match="name"):
            workspace.update(name=name, description=None, lesson_price=None)

    def test_bumps_the_update_timestamp(self, workspace):
        before = workspace.updated_at = PAST

        workspace.update(name="Physics", description=None, lesson_price=None)

        assert workspace.updated_at > before

    def test_leaves_the_status_alone(self, workspace):
        workspace.archive()

        workspace.update(name="Physics", description=None, lesson_price=None)

        assert workspace.status is WorkspaceStatus.ARCHIVED


class TestArchive:
    def test_moves_an_active_workspace_to_archived(self, workspace):
        workspace.archive()

        assert workspace.status is WorkspaceStatus.ARCHIVED
        assert not workspace.is_active

    def test_bumps_the_update_timestamp(self, workspace):
        before = workspace.updated_at = PAST

        workspace.archive()

        assert workspace.updated_at > before

    def test_rejects_an_already_archived_workspace(self, workspace):
        workspace.archive()

        with pytest.raises(InvalidStateError, match="already archived"):
            workspace.archive()


class TestActivate:
    def test_moves_an_archived_workspace_back(self, workspace):
        workspace.archive()

        workspace.activate()

        assert workspace.status is WorkspaceStatus.ACTIVE

    def test_rejects_an_already_active_workspace(self, workspace):
        with pytest.raises(InvalidStateError, match="already active"):
            workspace.activate()


class TestEquality:
    def test_compares_on_the_id_alone(self, workspace):
        same_id = workspace.model_copy(update={"name": "Physics"})

        assert same_id == workspace
        assert hash(same_id) == hash(workspace)

    def test_differs_from_another_workspace(self, workspace, make_workspace):
        assert workspace != make_workspace()

    def test_does_not_compare_to_other_types(self, workspace):
        assert workspace != "not a workspace"
