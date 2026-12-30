from datetime import datetime
from typing import Any
from zoneinfo import ZoneInfo

from sqlalchemy import ColumnElement, and_, delete, exists, func, insert, or_, select, update
from sqlalchemy.ext.asyncio import AsyncSession

from lumen.core.db.mapper import BaseMapper
from lumen.scheduling.domain.lesson import LessonStatus
from lumen.scheduling.domain.ports import LessonSeriesRepository
from lumen.scheduling.domain.recurrence import RecurrenceRule
from lumen.scheduling.domain.series import LessonSeries, LessonSeriesSummary, LessonTemplate
from lumen.scheduling.infrastructure.models import LessonModel, LessonSeriesModel
from lumen.scheduling.infrastructure.repositories.lesson import SCHEDULED_END
from lumen.shared.domain.ids import LessonSeriesId, UserId, WorkspaceId
from lumen.shared.domain.value_objects import Money
from lumen.shared.errors import ResourceNotFoundError


class LessonSeriesMapper(BaseMapper[LessonSeries, LessonSeriesModel]):
    def __init__(self) -> None:
        super().__init__(LessonSeries, LessonSeriesModel)

    def to_domain(self, model: LessonSeriesModel) -> LessonSeries:
        return LessonSeries(
            id=model.id,
            tutor_id=model.tutor_id,
            rule=RecurrenceRule.parse(model.rrule, model.dtstart, ZoneInfo(model.timezone)),
            template=LessonTemplate(
                workspace_id=model.workspace_id,
                title=model.title,
                description=model.description,
                meeting_url=model.meeting_url,
                duration_minutes=model.duration_minutes,
                price=Money.of(model.price, model.currency),
            ),
            created_at=model.created_at,
            updated_at=model.updated_at,
        )

    def to_dict(self, entity: LessonSeries) -> dict[str, Any]:
        price = entity.template.price
        return (
            entity.model_dump(exclude={"rule", "template"})
            | entity.template.model_dump(exclude={"price"})
            | {
                "rrule": entity.rule.rrule,
                "dtstart": entity.rule.dtstart,
                "timezone": entity.rule.timezone.key,
                "price": price.amount if price else None,
                "currency": price.currency if price else None,
            }
        )


lesson_series_mapper = LessonSeriesMapper()


class SqlAlchemyLessonSeriesRepository(LessonSeriesRepository):
    def __init__(self, session: AsyncSession) -> None:
        self.session = session

    async def create(self, series: LessonSeries) -> None:
        await self.session.execute(
            insert(LessonSeriesModel).values(**lesson_series_mapper.to_dict(series))
        )

    async def update(self, series: LessonSeries) -> None:
        values = lesson_series_mapper.to_dict(series)
        await self.session.execute(
            update(LessonSeriesModel)
            .where(LessonSeriesModel.id == values.pop("id"))
            .values(**values)
        )

    async def delete_if_empty(self, series_id: LessonSeriesId) -> None:
        await self.session.execute(
            delete(LessonSeriesModel).where(
                LessonSeriesModel.id == series_id,
                ~exists().where(LessonModel.series_id == series_id),
            )
        )

    async def get_by_id(self, series_id: LessonSeriesId) -> LessonSeries | None:
        model = await self.session.get(LessonSeriesModel, series_id)
        return lesson_series_mapper.to_domain(model) if model else None

    async def get_for_update(self, tutor_id: UserId, series_id: LessonSeriesId) -> LessonSeries:
        model = await self.session.scalar(
            select(LessonSeriesModel)
            .where(LessonSeriesModel.id == series_id, LessonSeriesModel.tutor_id == tutor_id)
            .with_for_update(key_share=True)
            .execution_options(populate_existing=True)
        )
        if model is None:
            raise ResourceNotFoundError("Lesson series", series_id)
        return lesson_series_mapper.to_domain(model)

    async def list_upcoming_for_update(
        self, tutor_id: UserId, workspace_id: WorkspaceId, now: datetime
    ) -> list[LessonSeries]:
        models = await self.session.scalars(
            select(LessonSeriesModel)
            .where(
                LessonSeriesModel.tutor_id == tutor_id,
                exists().where(
                    LessonModel.series_id == LessonSeriesModel.id,
                    LessonModel.scheduled_start > now,
                    or_(
                        LessonModel.workspace_id == workspace_id,
                        LessonSeriesModel.workspace_id == workspace_id,
                    ),
                ),
            )
            .order_by(LessonSeriesModel.id)
            .with_for_update(key_share=True)
            .execution_options(populate_existing=True)
        )
        return [lesson_series_mapper.to_domain(model) for model in models]

    async def get_for_tutor(
        self, tutor_id: UserId, series_id: LessonSeriesId
    ) -> LessonSeriesSummary:
        summaries = await self._summaries(tutor_id, LessonSeriesModel.id == series_id)
        if not summaries:
            raise ResourceNotFoundError("Lesson series", series_id)
        return summaries[0]

    async def list_for_tutor(self, tutor_id: UserId) -> list[LessonSeriesSummary]:
        return await self._summaries(tutor_id)

    async def list_upcoming_ids(self, tutor_id: UserId) -> list[LessonSeriesId]:
        series_ids = await self.session.scalars(
            select(LessonSeriesModel.id).where(
                LessonSeriesModel.tutor_id == tutor_id,
                exists().where(
                    LessonModel.series_id == LessonSeriesModel.id,
                    ~LessonModel.is_series_exception,
                    func.now() < SCHEDULED_END,
                ),
            )
        )
        return list(series_ids)

    async def _summaries(
        self, tutor_id: UserId, *filters: ColumnElement[bool]
    ) -> list[LessonSeriesSummary]:
        upcoming = LessonModel.scheduled_start > func.now()
        next_start = func.min(LessonModel.scheduled_start).filter(upcoming)
        rows = await self.session.execute(
            select(
                LessonSeriesModel,
                next_start,
                func.count(LessonModel.id).filter(~upcoming),
                func.count(LessonModel.id).filter(upcoming),
            )
            .outerjoin(
                LessonModel,
                and_(
                    LessonModel.series_id == LessonSeriesModel.id,
                    LessonModel.status != LessonStatus.CANCELLED.value,
                ),
            )
            .where(LessonSeriesModel.tutor_id == tutor_id, *filters)
            .group_by(LessonSeriesModel.id)
            .order_by(next_start.nulls_last(), LessonSeriesModel.id)
        )
        return [
            LessonSeriesSummary(lesson_series_mapper.to_domain(model), next_lesson, started, left)
            for model, next_lesson, started, left in rows
        ]
