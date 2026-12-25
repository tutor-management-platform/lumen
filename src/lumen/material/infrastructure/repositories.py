from sqlalchemy import ColumnElement, delete, func, insert, select, update
from sqlalchemy.ext.asyncio import AsyncSession

from lumen.core.db.mapper import BaseMapper
from lumen.core.errors import ResourceNotFoundError
from lumen.material.domain.category import MaterialCategory
from lumen.material.domain.material import Material
from lumen.material.domain.ports import MaterialCategoryRepository, MaterialRepository
from lumen.material.infrastructure.models import MaterialCategoryModel, MaterialModel
from lumen.shared.domain.ids import MaterialCategoryId, MaterialId, UserId


class MaterialMapper(BaseMapper[Material, MaterialModel]):
    def __init__(self) -> None:
        super().__init__(Material, MaterialModel)


material_mapper = MaterialMapper()


class MaterialCategoryMapper(BaseMapper[MaterialCategory, MaterialCategoryModel]):
    def __init__(self) -> None:
        super().__init__(MaterialCategory, MaterialCategoryModel)


material_category_mapper = MaterialCategoryMapper()


class SqlAlchemyMaterialRepository(MaterialRepository):
    def __init__(self, session: AsyncSession) -> None:
        self.session = session

    async def create(self, material: Material) -> None:
        await self.session.execute(
            insert(MaterialModel).values(**material_mapper.to_dict(material))
        )

    async def update(self, material: Material) -> None:
        values = material_mapper.to_dict(material)
        await self.session.execute(
            update(MaterialModel).where(MaterialModel.id == values.pop("id")).values(**values)
        )

    async def delete(self, material_id: MaterialId) -> None:
        await self.session.execute(delete(MaterialModel).where(MaterialModel.id == material_id))

    async def get_for_tutor(self, tutor_id: UserId, material_id: MaterialId) -> Material:
        model = await self.session.scalar(
            select(MaterialModel).where(
                MaterialModel.id == material_id, MaterialModel.tutor_id == tutor_id
            )
        )
        if model is None:
            raise ResourceNotFoundError("Material", material_id)
        return material_mapper.to_domain(model)

    async def get_by_ids(self, tutor_id: UserId, material_ids: list[MaterialId]) -> list[Material]:
        if not material_ids:
            return []

        models = (
            (
                await self.session.execute(
                    select(MaterialModel).where(
                        MaterialModel.tutor_id == tutor_id,
                        MaterialModel.id.in_(material_ids),
                    )
                )
            )
            .scalars()
            .all()
        )
        return [material_mapper.to_domain(model) for model in models]

    async def list_by_tutor(
        self, tutor_id: UserId, category_id: MaterialCategoryId | None, limit: int, offset: int
    ) -> list[Material]:
        models = (
            (
                await self.session.execute(
                    select(MaterialModel)
                    .where(*self._filters(tutor_id, category_id))
                    .order_by(MaterialModel.created_at.desc())
                    .limit(limit)
                    .offset(offset)
                )
            )
            .scalars()
            .all()
        )
        return [material_mapper.to_domain(model) for model in models]

    async def count_by_tutor(self, tutor_id: UserId, category_id: MaterialCategoryId | None) -> int:
        return (
            await self.session.execute(
                select(func.count())
                .select_from(MaterialModel)
                .where(*self._filters(tutor_id, category_id))
            )
        ).scalar_one()

    def _filters(
        self, tutor_id: UserId, category_id: MaterialCategoryId | None
    ) -> list[ColumnElement[bool]]:
        filters: list[ColumnElement[bool]] = [MaterialModel.tutor_id == tutor_id]
        if category_id is not None:
            filters.append(MaterialModel.category_id == category_id)
        return filters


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

    async def get_for_tutor(
        self, tutor_id: UserId, category_id: MaterialCategoryId
    ) -> MaterialCategory:
        model = await self.session.scalar(
            select(MaterialCategoryModel).where(
                MaterialCategoryModel.id == category_id,
                MaterialCategoryModel.tutor_id == tutor_id,
            )
        )
        if model is None:
            raise ResourceNotFoundError("Material category", category_id)
        return material_category_mapper.to_domain(model)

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
