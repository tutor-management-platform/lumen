from sqlalchemy import delete, func, insert, select, update
from sqlalchemy.ext.asyncio import AsyncSession

from lumen.material.domain.entities import MaterialCategory
from lumen.material.domain.interfaces.repositories import MaterialCategoryRepository
from lumen.material.infrastructure.db.mappers import material_category_mapper
from lumen.material.infrastructure.db.models import MaterialCategoryModel
from lumen.shared.domain.ids import MaterialCategoryId, UserId


class SqlAlchemyMaterialCategoryRepository(MaterialCategoryRepository):
    def __init__(self, session: AsyncSession) -> None:
        self.session = session

    async def create(self, category: MaterialCategory) -> None:
        await self.session.execute(
            insert(MaterialCategoryModel).values(**material_category_mapper.to_dict(category))
        )

    async def update(self, category: MaterialCategory) -> None:
        values = material_category_mapper.to_dict(category)
        await self.session.execute(
            update(MaterialCategoryModel)
            .where(MaterialCategoryModel.id == values.pop("id"))
            .values(**values)
        )

    async def delete(self, category_id: MaterialCategoryId) -> None:
        await self.session.execute(
            delete(MaterialCategoryModel).where(MaterialCategoryModel.id == category_id)
        )

    async def get_by_id(self, category_id: MaterialCategoryId) -> MaterialCategory | None:
        model = await self.session.get(MaterialCategoryModel, category_id)
        return material_category_mapper.to_domain(model) if model else None

    async def list_by_tutor(self, tutor_id: UserId) -> list[MaterialCategory]:
        models = (
            (
                await self.session.execute(
                    select(MaterialCategoryModel)
                    .where(MaterialCategoryModel.tutor_id == tutor_id)
                    .order_by(func.lower(MaterialCategoryModel.name))
                )
            )
            .scalars()
            .all()
        )
        return [material_category_mapper.to_domain(model) for model in models]

    async def exists(self, tutor_id: UserId, category_id: MaterialCategoryId) -> bool:
        return (
            await self.session.execute(
                select(MaterialCategoryModel.id).where(
                    MaterialCategoryModel.id == category_id,
                    MaterialCategoryModel.tutor_id == tutor_id,
                )
            )
        ).scalar_one_or_none() is not None

    async def exists_with_name(self, tutor_id: UserId, name: str) -> bool:
        return (
            await self.session.execute(
                select(MaterialCategoryModel.id).where(
                    MaterialCategoryModel.tutor_id == tutor_id,
                    func.lower(MaterialCategoryModel.name) == name.lower(),
                )
            )
        ).scalar_one_or_none() is not None
