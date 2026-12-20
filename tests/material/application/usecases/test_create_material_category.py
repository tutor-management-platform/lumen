import pytest

from lumen.core.errors import ResourceAlreadyExistsError
from lumen.material.application.dto import CreateMaterialCategoryCommand
from lumen.material.application.usecases import CreateMaterialCategoryUseCase
from lumen.material.domain.enums import MaterialCategoryColor


@pytest.fixture
def use_case(uow, category_repo) -> CreateMaterialCategoryUseCase:
    return CreateMaterialCategoryUseCase(uow, category_repo)


class TestCreateMaterialCategory:
    async def test_stores_the_category_with_the_chosen_colour(
        self, use_case, category_repo, uow, tutor_id
    ):
        created = await use_case(
            tutor_id,
            CreateMaterialCategoryCommand(name="Grammar", color=MaterialCategoryColor.BLUE),
        )

        assert (created.tutor_id, created.name, created.color) == (
            tutor_id,
            "Grammar",
            MaterialCategoryColor.BLUE,
        )
        category_repo.create.assert_awaited_once_with(created)
        uow.commit.assert_awaited_once()

    async def test_rejects_a_name_the_tutor_already_uses(self, use_case, category_repo, tutor_id):
        category_repo.exists_with_name.return_value = True

        with pytest.raises(ResourceAlreadyExistsError):
            await use_case(tutor_id, CreateMaterialCategoryCommand(name="Grammar"))

        category_repo.create.assert_not_awaited()
