from sqlalchemy import ColumnElement, delete, func, insert, select, update
from sqlalchemy.ext.asyncio import AsyncSession

from lumen.material.domain.entities import Material
from lumen.material.domain.interfaces.repositories import MaterialRepository
from lumen.material.infrastructure.db.mappers import material_mapper
from lumen.material.infrastructure.db.models import MaterialModel
from lumen.shared.domain.ids import MaterialCategoryId, MaterialId, UserId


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

    async def get_by_id(self, material_id: MaterialId) -> Material | None:
        model = await self.session.get(MaterialModel, material_id)
        return material_mapper.to_domain(model) if model else None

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
