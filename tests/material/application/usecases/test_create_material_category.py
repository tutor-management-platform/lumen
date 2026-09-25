import pytest

from lumen.core.errors import ResourceAlreadyExistsError
from lumen.material.application.dto import CreateMaterialCategoryCommand
from lumen.material.application.usecases import CreateMaterialCategoryUseCase
from lumen.material.domain.enums import MaterialCategoryColor


@pytest.fixture
def use_case(uow, category_repo) -> CreateMaterialCategoryUseCase:
    return CreateMaterialCategoryUseCase(uow, category_repo)


class TestCreateMaterialCategory:
    async def test_stores_the_category(self, use_case, category_repo, uow, tutor_id):
        created = await use_case(tutor_id, CreateMaterialCategoryCommand(name="Grammar"))

        assert created.tutor_id == tutor_id
        assert created.name == "Grammar"
        category_repo.create.assert_awaited_once_with(created)
        uow.commit.assert_awaited_once()

    async def test_rejects_a_name_the_tutor_already_uses(self, use_case, category_repo, tutor_id):
        category_repo.exists_with_name.return_value = True

        with pytest.raises(ResourceAlreadyExistsError):
            await use_case(tutor_id, CreateMaterialCategoryCommand(name="Grammar"))

        category_repo.create.assert_not_awaited()

    async def test_starts_a_category_neutral(self, use_case, tutor_id):
        created = await use_case(tutor_id, CreateMaterialCategoryCommand(name="Grammar"))

        assert created.color is MaterialCategoryColor.SLATE

    async def test_keeps_the_chosen_colour(self, use_case, tutor_id):
        created = await use_case(
            tutor_id,
            CreateMaterialCategoryCommand(name="Grammar", color=MaterialCategoryColor.BLUE),
        )

        assert created.color is MaterialCategoryColor.BLUE

    @pytest.mark.parametrize("name", ["", "   ", "x" * 101])
    def test_rejects_an_unusable_name(self, name):
        with pytest.raises(ValueError, match="name"):
            CreateMaterialCategoryCommand(name=name)
