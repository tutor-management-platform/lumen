import pytest

from lumen.core.errors import ResourceNotFoundError
from lumen.core.schemas.pagination import PageRequest
from lumen.workspace.application.usecases import GetWorkspaceMaterialsUseCase
from lumen.workspace.domain.entities import WorkspaceMaterial


@pytest.fixture
def use_case(workspace_repo, attachment_repo, get_materials_by_ids) -> GetWorkspaceMaterialsUseCase:
    return GetWorkspaceMaterialsUseCase(workspace_repo, attachment_repo, get_materials_by_ids)


class TestGetWorkspaceMaterials:
    async def test_returns_a_page_of_attached_materials(
        self,
        use_case,
        attachment_repo,
        get_materials_by_ids,
        workspace,
        tutor_id,
        material,
    ):
        attachment = WorkspaceMaterial(workspace_id=workspace.id, material_id=material.id)
        attachment_repo.list_by_workspace.return_value = [attachment]
        attachment_repo.count_by_workspace.return_value = 1
        get_materials_by_ids.return_value = [material]

        page = await use_case(tutor_id, workspace.id, PageRequest(page=0, size=20))

        assert [entry.material.id for entry in page.content] == [material.id]
        assert [entry.attached_at for entry in page.content] == [attachment.attached_at]
        assert page.total_elements == 1
        attachment_repo.list_by_workspace.assert_awaited_once_with(workspace.id, 20, 0)
        get_materials_by_ids.assert_awaited_once_with(tutor_id, [material.id])

    async def test_keeps_the_order_the_material_lookup_returns(
        self,
        use_case,
        attachment_repo,
        get_materials_by_ids,
        workspace,
        tutor_id,
        make_material,
    ):
        older = make_material(title="Older")
        newer = make_material(title="Newer")
        attachment_repo.list_by_workspace.return_value = [
            WorkspaceMaterial(workspace_id=workspace.id, material_id=newer.id),
            WorkspaceMaterial(workspace_id=workspace.id, material_id=older.id),
        ]
        attachment_repo.count_by_workspace.return_value = 2
        get_materials_by_ids.return_value = [newer, older]

        page = await use_case(tutor_id, workspace.id, PageRequest(page=0, size=20))

        assert [entry.material.title for entry in page.content] == ["Newer", "Older"]

    async def test_asks_for_the_requested_page(
        self, use_case, attachment_repo, workspace, tutor_id
    ):
        await use_case(tutor_id, workspace.id, PageRequest(page=2, size=10))

        attachment_repo.list_by_workspace.assert_awaited_once_with(workspace.id, 10, 20)

    async def test_returns_an_empty_page_for_a_workspace_without_materials(
        self, use_case, workspace, tutor_id
    ):
        page = await use_case(tutor_id, workspace.id, PageRequest(page=0, size=20))

        assert page.content == []
        assert page.total_elements == 0

    async def test_rejects_an_unknown_workspace(
        self, use_case, workspace_repo, workspace, tutor_id
    ):
        workspace_repo.get_by_id.return_value = None

        with pytest.raises(ResourceNotFoundError):
            await use_case(tutor_id, workspace.id, PageRequest(page=0, size=20))

    async def test_rejects_another_tutors_workspace(self, use_case, workspace, other_tutor_id):
        with pytest.raises(ResourceNotFoundError):
            await use_case(other_tutor_id, workspace.id, PageRequest(page=0, size=20))
