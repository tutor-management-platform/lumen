from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from lumen.material.domain.interfaces.repositories import MaterialCategoryRepository
from lumen.material.infrastructure.db.models import MaterialCategoryModel
from lumen.shared.domain.ids import MaterialCategoryId, UserId


class SqlAlchemyMaterialCategoryRepository(MaterialCategoryRepository):
    def __init__(self, session: AsyncSession) -> None:
        self.session = session

    async def exists(self, tutor_id: UserId, category_id: MaterialCategoryId) -> bool:
        return (
            await self.session.execute(
                select(MaterialCategoryModel.id).where(
                    MaterialCategoryModel.id == category_id,
                    MaterialCategoryModel.tutor_id == tutor_id,
                )
            )
        ).scalar_one_or_none() is not None
