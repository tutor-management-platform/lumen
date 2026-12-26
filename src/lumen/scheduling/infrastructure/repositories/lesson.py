from collections.abc import Awaitable
from datetime import UTC, datetime
from typing import Any

from sqlalchemy import (
    ColumnElement,
    and_,
    delete,
    func,
    insert,
    or_,
    select,
    text,
)
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from lumen.core.db.mapper import BaseMapper
from lumen.core.db.versioning import update_versioned
from lumen.core.errors import ResourceConflictError, ResourceNotFoundError
from lumen.scheduling.domain.lesson import Lesson, LessonStatus, MeetingPlatform
from lumen.scheduling.domain.ports import LessonRepository
from lumen.scheduling.infrastructure.models import LESSON_PERIOD, LessonModel
from lumen.shared.domain.ids import LessonId, UserId, WorkspaceId
from lumen.shared.domain.value_objects import Money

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
            version=model.version,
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
        await self._write(
            lesson,
            self.session.execute(insert(LessonModel).values(**lesson_mapper.to_dict(lesson))),
        )

    async def update(self, lesson: Lesson) -> None:
        await self._write(
            lesson,
            update_versioned(self.session, LessonModel, lesson, lesson_mapper.to_dict(lesson)),
        )

    async def _write(self, lesson: Lesson, write: Awaitable[object]) -> None:
        try:
            async with self.session.begin_nested():
                await write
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
