from lumen.core.db.uow import UnitOfWork
from lumen.core.errors import ResourceAlreadyExistsError
from lumen.material.application.materials import GetMaterialUseCase
from lumen.shared.domain.ids import HomeworkId, MaterialId, UserId
from lumen.workspace.application.dto import HomeworkAttachmentEntry
from lumen.workspace.application.usecases.get_owned_homework import GetOwnedHomeworkUseCase
from lumen.workspace.domain.entities import HomeworkMaterial
from lumen.workspace.domain.interfaces.repositories import HomeworkMaterialRepository


class AttachMaterialToHomeworkUseCase:
    def __init__(
        self,
        uow: UnitOfWork,
        homework_material_repo: HomeworkMaterialRepository,
        get_owned_homework: GetOwnedHomeworkUseCase,
        get_material: GetMaterialUseCase,
    ) -> None:
        self.uow = uow
        self.homework_material_repo = homework_material_repo
        self.get_owned_homework = get_owned_homework
        self.get_material = get_material

    async def __call__(
        self, tutor_id: UserId, homework_id: HomeworkId, material_id: MaterialId
    ) -> HomeworkAttachmentEntry:
        await self.get_owned_homework(tutor_id, homework_id)
        material = await self.get_material(tutor_id, material_id)

        if await self.homework_material_repo.exists(homework_id, material_id):
            raise ResourceAlreadyExistsError("Homework material", material_id)

        link = HomeworkMaterial(homework_id=homework_id, material_id=material_id)
        await self.homework_material_repo.create(link)
        await self.uow.commit()

        return HomeworkAttachmentEntry.of_material(material, link.attached_at)
