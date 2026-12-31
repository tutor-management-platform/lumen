from collections.abc import Sequence
from datetime import UTC, datetime
from typing import Any

from sqlalchemy import (
    ColumnElement,
    DateTime,
    Executable,
    Uuid,
    Values,
    and_,
    column,
    delete,
    func,
    insert,
    literal_column,
    or_,
    select,
    true,
    update,
)
from sqlalchemy.dialects.postgresql import TSRANGE, Range
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from lumen.core.db.mapper import BaseMapper
from lumen.scheduling.domain.lesson import Lesson, LessonStatus, MeetingPlatform
from lumen.scheduling.domain.ports import LessonRepository
from lumen.scheduling.infrastructure.models import LESSON_PERIOD, LessonModel
from lumen.shared.domain.ids import LessonId, LessonSeriesId, UserId, WorkspaceId
from lumen.shared.domain.value_objects import Money
from lumen.shared.errors import (
    ResourceConflictError,
    ResourceNotFoundError,
    ScheduleConflict,
    ScheduleConflictError,
)

EXCLUSION_VIOLATION = "23P01"
SCHEDULED_END = LessonModel.scheduled_start + func.make_interval(
    0, 0, 0, 0, 0, LessonModel.duration_minutes
)


class LessonMapper(BaseMapper[Lesson, LessonModel]):
    def __init__(self) -> None:
        super().__init__(Lesson, LessonModel)

    def to_domain(self, model: LessonModel) -> Lesson:
        return Lesson(
            id=model.id,
            tutor_id=model.tutor_id,
            workspace_id=model.workspace_id,
            series_id=model.series_id,
            is_series_exception=model.is_series_exception,
            title=model.title,
            description=model.description,
            meeting_url=model.meeting_url,
            meeting_platform=(
                MeetingPlatform(model.meeting_platform) if model.meeting_platform else None
            ),
            meeting_id=model.meeting_id,
            scheduled_start=model.scheduled_start,
            duration_minutes=model.duration_minutes,
            status=LessonStatus(model.status),
            chargeable=model.chargeable,
            price=Money.of(model.price, model.currency),
            created_at=model.created_at,
            updated_at=model.updated_at,
        )

    def to_dict(self, entity: Lesson) -> dict[str, Any]:
        price = entity.price
        return super().to_dict(entity) | {
            "price": price.amount if price else None,
            "currency": price.currency if price else None,
            "status": entity.status.value,
            "meeting_platform": entity.meeting_platform.value if entity.meeting_platform else None,
        }


lesson_mapper = LessonMapper()


def _update_values(lesson: Lesson) -> dict[str, Any]:
    values = lesson_mapper.to_dict(lesson)
    del values["series_id"]
    return values


def _utc(moment: datetime) -> datetime:
    return moment.astimezone(UTC).replace(tzinfo=None)


def _filters(
    owner: ColumnElement[bool],
    start: datetime,
    end: datetime,
    status: LessonStatus | None,
    workspace_id: WorkspaceId | None,
) -> list[ColumnElement[bool]]:
    filters: list[ColumnElement[bool]] = [
        owner,
        LessonModel.scheduled_start < end,
        start < SCHEDULED_END,
    ]
    ended = func.now() >= SCHEDULED_END
    if status is LessonStatus.SCHEDULED:
        filters.append(and_(LessonModel.status == status.value, ~ended))
    elif status is LessonStatus.COMPLETED:
        filters.append(
            or_(
                LessonModel.status == status.value,
                and_(LessonModel.status == LessonStatus.SCHEDULED.value, ended),
            )
        )
    elif status is not None:
        filters.append(LessonModel.status == status.value)
    if workspace_id is not None:
        filters.append(LessonModel.workspace_id == workspace_id)
    return filters


class SqlAlchemyLessonRepository(LessonRepository):
    def __init__(self, session: AsyncSession) -> None:
        self.session = session

    async def create(self, lesson: Lesson) -> None:
        await self._write_one(lesson, insert(LessonModel).values(**lesson_mapper.to_dict(lesson)))

    async def create_many(self, lessons: Sequence[Lesson]) -> None:
        await self._write(
            lessons,
            insert(LessonModel).values([lesson_mapper.to_dict(lesson) for lesson in lessons]),
        )

    async def update(self, lesson: Lesson) -> None:
        values = _update_values(lesson)
        await self._write_one(
            lesson, update(LessonModel).where(LessonModel.id == values.pop("id")).values(**values)
        )

    async def update_many(self, lessons: Sequence[Lesson]) -> None:
        async with self.session.begin_nested():
            await self.session.execute(
                update(LessonModel)
                .where(LessonModel.id.in_([lesson.id for lesson in lessons]))
                .values(status=LessonStatus.CANCELLED.value)
            )
            await self._write(
                lessons, update(LessonModel), [_update_values(lesson) for lesson in lessons]
            )

    async def move_to_series(
        self, lesson_ids: Sequence[LessonId], series_id: LessonSeriesId
    ) -> None:
        await self.session.execute(
            update(LessonModel).where(LessonModel.id.in_(lesson_ids)).values(series_id=series_id)
        )

    async def detach_from_series(self, series_id: LessonSeriesId) -> None:
        await self.session.execute(
            update(LessonModel)
            .where(LessonModel.series_id == series_id)
            .values(series_id=None, is_series_exception=False)
        )

    async def _write_one(self, lesson: Lesson, statement: Executable) -> None:
        try:
            await self._write([lesson], statement)
        except ScheduleConflictError as exc:
            overlapping_id = exc.conflicts[0].conflicting_id
            raise ResourceConflictError(
                f"Lesson overlaps an existing lesson: {overlapping_id}", overlapping_id
            ) from exc

    async def _write(
        self,
        lessons: Sequence[Lesson],
        statement: Executable,
        parameters: list[dict[str, Any]] | None = None,
    ) -> None:
        try:
            async with self.session.begin_nested():
                await self.session.execute(statement, parameters)
        except IntegrityError as exc:
            if getattr(exc.orig, "sqlstate", None) != EXCLUSION_VIOLATION:
                raise
            conflicts = await self.find_conflicts(lessons)
            if not conflicts:
                raise
            raise ScheduleConflictError(conflicts) from exc

    async def find_conflicts(self, lessons: Sequence[Lesson]) -> list[ScheduleConflict]:
        if not lessons:
            return []
        given = Values(
            column("tutor_id", Uuid),
            column("start", DateTime(timezone=True)),
            column("period", TSRANGE),
            name="given",
        ).data(
            [
                (
                    lesson.tutor_id,
                    lesson.scheduled_start,
                    Range(_utc(lesson.scheduled_start), _utc(lesson.scheduled_end)),
                )
                for lesson in lessons
            ]
        )
        earliest = (
            select(LessonModel.id)
            .where(
                LessonModel.tutor_id == given.c.tutor_id,
                LessonModel.id.not_in([lesson.id for lesson in lessons]),
                LessonModel.status != LessonStatus.CANCELLED.value,
                literal_column(LESSON_PERIOD, TSRANGE).overlaps(given.c.period),
            )
            .order_by(LessonModel.scheduled_start)
            .limit(1)
            .lateral()
        )
        rows = await self.session.execute(
            select(given.c.start, earliest.c.id).join(earliest, true()).order_by(given.c.start)
        )
        return [ScheduleConflict(start, conflicting_id) for start, conflicting_id in rows]

    async def delete(self, lesson_id: LessonId) -> None:
        await self.session.execute(delete(LessonModel).where(LessonModel.id == lesson_id))

    async def delete_many(self, lesson_ids: Sequence[LessonId]) -> None:
        await self.session.execute(delete(LessonModel).where(LessonModel.id.in_(lesson_ids)))

    async def list_for_update(self, series_id: LessonSeriesId) -> list[Lesson]:
        models = await self.session.scalars(
            select(LessonModel)
            .where(LessonModel.series_id == series_id)
            .with_for_update(key_share=True)
            .execution_options(populate_existing=True)
        )
        return sorted(
            (lesson_mapper.to_domain(model) for model in models),
            key=lambda lesson: lesson.scheduled_start,
        )

    async def list_regular_starts(self, series_id: LessonSeriesId) -> list[datetime]:
        starts = await self.session.scalars(
            select(LessonModel.scheduled_start)
            .where(LessonModel.series_id == series_id, ~LessonModel.is_series_exception)
            .order_by(LessonModel.scheduled_start)
        )
        return list(starts)

    async def get_by_id(self, lesson_id: LessonId) -> Lesson | None:
        model = await self.session.get(LessonModel, lesson_id)
        return lesson_mapper.to_domain(model) if model else None

    async def get_for_tutor(self, tutor_id: UserId, lesson_id: LessonId) -> Lesson:
        model = await self.session.scalar(
            select(LessonModel).where(LessonModel.id == lesson_id, LessonModel.tutor_id == tutor_id)
        )
        if model is None:
            raise ResourceNotFoundError("Lesson", lesson_id)
        return lesson_mapper.to_domain(model)

    async def list_in_range(
        self,
        tutor_id: UserId,
        start: datetime,
        end: datetime,
        status: LessonStatus | None,
        workspace_id: WorkspaceId | None,
    ) -> list[Lesson]:
        models = (
            (
                await self.session.execute(
                    select(LessonModel)
                    .where(
                        *_filters(
                            LessonModel.tutor_id == tutor_id, start, end, status, workspace_id
                        )
                    )
                    .order_by(LessonModel.scheduled_start)
                )
            )
            .scalars()
            .all()
        )
        return [lesson_mapper.to_domain(model) for model in models]

    async def get_in_workspaces(
        self, workspace_ids: Sequence[WorkspaceId], lesson_id: LessonId
    ) -> Lesson:
        model = await self.session.scalar(
            select(LessonModel).where(
                LessonModel.id == lesson_id, LessonModel.workspace_id.in_(workspace_ids)
            )
        )
        if model is None:
            raise ResourceNotFoundError("Lesson", lesson_id)
        return lesson_mapper.to_domain(model)

    async def list_in_workspaces(
        self,
        workspace_ids: Sequence[WorkspaceId],
        start: datetime,
        end: datetime,
        status: LessonStatus | None,
        workspace_id: WorkspaceId | None,
    ) -> list[Lesson]:
        owner = LessonModel.workspace_id.in_(workspace_ids)
        models = (
            (
                await self.session.execute(
                    select(LessonModel)
                    .where(*_filters(owner, start, end, status, workspace_id))
                    .order_by(LessonModel.scheduled_start, LessonModel.id)
                )
            )
            .scalars()
            .all()
        )
        return [lesson_mapper.to_domain(model) for model in models]

    async def list_billable(self, tutor_id: UserId, until: datetime) -> list[Lesson]:
        models = (
            (
                await self.session.execute(
                    select(LessonModel)
                    .where(
                        LessonModel.tutor_id == tutor_id,
                        LessonModel.workspace_id.is_not(None),
                        LessonModel.price.is_not(None),
                        or_(
                            LessonModel.status == LessonStatus.COMPLETED.value,
                            and_(
                                LessonModel.status == LessonStatus.SCHEDULED.value,
                                LessonModel.scheduled_start < until,
                            ),
                            LessonModel.chargeable,
                        ),
                    )
                    .order_by(LessonModel.scheduled_start)
                )
            )
            .scalars()
            .all()
        )
        return [lesson_mapper.to_domain(model) for model in models]

    async def list_upcoming_ids(self, tutor_id: UserId) -> list[LessonId]:
        return list(
            (
                await self.session.execute(
                    select(LessonModel.id).where(
                        LessonModel.tutor_id == tutor_id,
                        LessonModel.status != LessonStatus.CANCELLED.value,
                        or_(LessonModel.series_id.is_(None), LessonModel.is_series_exception),
                        func.now() < SCHEDULED_END,
                    )
                )
            ).scalars()
        )
