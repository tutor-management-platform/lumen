from unittest.mock import AsyncMock

import pytest

from lumen.core.errors import ResourceAlreadyExistsError, ResourceNotFoundError
from lumen.workspace.application.usecases.attach_material_to_homework import (
    AttachMaterialToHomeworkUseCase,
)
from lumen.workspace.domain.enums import AttachmentKind, AttachmentSource


@pytest.fixture
def get_material(material) -> AsyncMock:
    return AsyncMock(return_value=material)


@pytest.fixture
def use_case(uow, homework_material_repo, get_owned_homework, get_material):
    return AttachMaterialToHomeworkUseCase(
        uow, homework_material_repo, get_owned_homework, get_material
    )


async def test_links_a_library_material(
    use_case, homework_material_repo, get_material, uow, homework, material, tutor_id
):
    entry = await use_case(tutor_id, homework.id, material.id)

    get_material.assert_awaited_once_with(tutor_id, material.id)
    [link], _ = homework_material_repo.create.await_args
    assert (link.homework_id, link.material_id) == (homework.id, material.id)
    assert entry.id == material.id
    assert entry.kind is AttachmentKind.FILE
    assert entry.source is AttachmentSource.LIBRARY
    assert entry.name == material.title
    uow.commit.assert_awaited_once()


async def test_refuses_a_material_of_another_tutor(
    use_case, homework_material_repo, get_material, homework, material, tutor_id
):
    get_material.side_effect = ResourceNotFoundError("Material", material.id)

    with pytest.raises(ResourceNotFoundError):
        await use_case(tutor_id, homework.id, material.id)
    homework_material_repo.create.assert_not_awaited()


async def test_refuses_the_same_material_twice(
    use_case, homework_material_repo, uow, homework, material, tutor_id
):
    homework_material_repo.exists.return_value = True

    with pytest.raises(ResourceAlreadyExistsError):
        await use_case(tutor_id, homework.id, material.id)
    homework_material_repo.create.assert_not_awaited()
    uow.commit.assert_not_awaited()


@pytest.mark.usefixtures("foreign_homework")
async def test_refuses_a_foreign_homework(
    use_case, homework_material_repo, get_material, homework, material, tutor_id
):
    with pytest.raises(ResourceNotFoundError):
        await use_case(tutor_id, homework.id, material.id)
    get_material.assert_not_awaited()
    homework_material_repo.create.assert_not_awaited()
