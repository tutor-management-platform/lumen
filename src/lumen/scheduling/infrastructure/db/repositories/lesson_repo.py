from datetime import UTC, datetime

from sqlalchemy import (
    ColumnElement,
    Executable,
    and_,
    delete,
    func,
    insert,
    or_,
    select,
    text,
    update,
)
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from lumen.core.errors import ResourceConflictError
from lumen.scheduling.domain.entities import Lesson, LessonStatus
from lumen.scheduling.domain.interfaces.repositories import LessonRepository
from lumen.scheduling.infrastructure.db.mappers import lesson_mapper
from lumen.scheduling.infrastructure.db.models import LessonModel
from lumen.scheduling.infrastructure.db.models.lesson import LESSON_PERIOD
from lumen.shared.domain.ids import LessonId, UserId, WorkspaceId

EXCLUSION_VIOLATION = "23P01"
SCHEDULED_END = LessonModel.scheduled_start + func.make_interval(
    0, 0, 0, 0, 0, LessonModel.duration_minutes
)


def _utc(moment: datetime) -> datetime:
    return moment.astimezone(UTC).replace(tzinfo=None)


def _filters(
    tutor_id: UserId,
    start: datetime,
    end: datetime,
    status: LessonStatus | None,
    workspace_id: WorkspaceId | None,
) -> list[ColumnElement[bool]]:
    filters: list[ColumnElement[bool]] = [
        LessonModel.tutor_id == tutor_id,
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
        await self._write(lesson, insert(LessonModel).values(**lesson_mapper.to_dict(lesson)))

    async def update(self, lesson: Lesson) -> None:
        values = lesson_mapper.to_dict(lesson)
        await self._write(
            lesson, update(LessonModel).where(LessonModel.id == values.pop("id")).values(**values)
        )

    async def _write(self, lesson: Lesson, statement: Executable) -> None:
        try:
            async with self.session.begin_nested():
                await self.session.execute(statement)
        except IntegrityError as exc:
            if getattr(exc.orig, "sqlstate", None) != EXCLUSION_VIOLATION:
                raise
            overlapping_id = await self._find_overlapping(lesson)
            if overlapping_id is None:
                raise
            raise ResourceConflictError(
                f"Lesson overlaps an existing lesson: {overlapping_id}", overlapping_id
            ) from exc

    async def _find_overlapping(self, lesson: Lesson) -> LessonId | None:
        return (
            await self.session.execute(
                select(LessonModel.id)
                .where(
                    LessonModel.tutor_id == lesson.tutor_id,
                    LessonModel.id != lesson.id,
                    LessonModel.status != LessonStatus.CANCELLED.value,
                    text(
                        f"{LESSON_PERIOD} && "
                        "tsrange(CAST(:start AS timestamp), CAST(:end AS timestamp))"
                    ).bindparams(
                        start=_utc(lesson.scheduled_start), end=_utc(lesson.scheduled_end)
                    ),
                )
                .order_by(LessonModel.scheduled_start)
                .limit(1)
            )
        ).scalar_one_or_none()

    async def delete(self, lesson_id: LessonId) -> None:
        await self.session.execute(delete(LessonModel).where(LessonModel.id == lesson_id))

    async def get_by_id(self, lesson_id: LessonId) -> Lesson | None:
        model = await self.session.get(LessonModel, lesson_id)
        return lesson_mapper.to_domain(model) if model else None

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
                    .where(*_filters(tutor_id, start, end, status, workspace_id))
                    .order_by(LessonModel.scheduled_start)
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
                        LessonModel.scheduled_start < until,
                        or_(
                            LessonModel.status != LessonStatus.CANCELLED.value,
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
                        func.now() < SCHEDULED_END,
                    )
                )
            ).scalars()
        )
