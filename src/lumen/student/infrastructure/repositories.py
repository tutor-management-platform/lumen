from typing import Any

from sqlalchemy import ColumnElement, func, insert, select, update
from sqlalchemy.ext.asyncio import AsyncSession

from lumen.core.db.mapper import BaseMapper
from lumen.core.errors import ResourceNotFoundError
from lumen.shared.domain.ids import StudentInvitationId, TutorStudentId, UserId
from lumen.shared.domain.value_objects import Money
from lumen.student.domain.invitation import InvitationStatus, StudentInvitation
from lumen.student.domain.ports import StudentInvitationRepository, TutorStudentRepository
from lumen.student.domain.student import StudentStatus, TutorStudent
from lumen.student.infrastructure.models import StudentInvitationModel, TutorStudentModel


class TutorStudentMapper(BaseMapper[TutorStudent, TutorStudentModel]):
    def __init__(self) -> None:
        super().__init__(TutorStudent, TutorStudentModel)

    def to_domain(self, model: TutorStudentModel) -> TutorStudent:
        return TutorStudent(
            id=model.id,
            tutor_id=model.tutor_id,
            student_id=model.student_id,
            notes=model.notes,
            custom_lesson_price=Money.of(model.custom_lesson_price, model.currency),
            status=StudentStatus(model.status),
            created_at=model.created_at,
            updated_at=model.updated_at,
        )

    def to_dict(self, entity: TutorStudent) -> dict[str, Any]:
        price = entity.custom_lesson_price
        return super().to_dict(entity) | {
            "custom_lesson_price": price.amount if price else None,
            "currency": price.currency if price else None,
            "status": entity.status.value,
        }


tutor_student_mapper = TutorStudentMapper()


class StudentInvitationMapper(BaseMapper[StudentInvitation, StudentInvitationModel]):
    def __init__(self) -> None:
        super().__init__(StudentInvitation, StudentInvitationModel)

    def to_domain(self, model: StudentInvitationModel) -> StudentInvitation:
        return StudentInvitation(
            id=model.id,
            tutor_id=model.tutor_id,
            email=model.email,
            token_hash=model.token_hash,
            status=InvitationStatus(model.status),
            expires_at=model.expires_at,
            last_sent_at=model.last_sent_at,
            send_failed_at=model.send_failed_at,
            responded_at=model.responded_at,
            created_at=model.created_at,
            updated_at=model.updated_at,
        )

    def to_dict(self, entity: StudentInvitation) -> dict[str, Any]:
        return super().to_dict(entity) | {"status": entity.status.value}


student_invitation_mapper = StudentInvitationMapper()


def _student_filters(tutor_id: UserId, status: StudentStatus | None) -> list[ColumnElement[bool]]:
    filters: list[ColumnElement[bool]] = [TutorStudentModel.tutor_id == tutor_id]
    if status is not None:
        filters.append(TutorStudentModel.status == status.value)
    return filters


class SqlAlchemyTutorStudentRepository(TutorStudentRepository):
    def __init__(self, session: AsyncSession) -> None:
        self.session = session

    async def create(self, tutor_student: TutorStudent) -> None:
        await self.session.execute(
            insert(TutorStudentModel).values(**tutor_student_mapper.to_dict(tutor_student))
        )

    async def update(self, tutor_student: TutorStudent) -> None:
        values = tutor_student_mapper.to_dict(tutor_student)
        await self.session.execute(
            update(TutorStudentModel)
            .where(TutorStudentModel.id == values.pop("id"))
            .values(**values)
        )

    async def get_by_id(self, tutor_student_id: TutorStudentId) -> TutorStudent | None:
        model = await self.session.get(TutorStudentModel, tutor_student_id)
        return tutor_student_mapper.to_domain(model) if model else None

    async def get_for_tutor(
        self, tutor_id: UserId, tutor_student_id: TutorStudentId
    ) -> TutorStudent:
        model = await self.session.scalar(
            select(TutorStudentModel).where(
                TutorStudentModel.id == tutor_student_id, TutorStudentModel.tutor_id == tutor_id
            )
        )
        if model is None:
            raise ResourceNotFoundError("TutorStudent", tutor_student_id)
        return tutor_student_mapper.to_domain(model)

    async def get_by_ids(self, tutor_student_ids: list[TutorStudentId]) -> list[TutorStudent]:
        models = (
            (
                await self.session.execute(
                    select(TutorStudentModel).where(TutorStudentModel.id.in_(tutor_student_ids))
                )
            )
            .scalars()
            .all()
        )
        return [tutor_student_mapper.to_domain(model) for model in models]

    async def exists(self, *, tutor_id: UserId, student_id: UserId) -> bool:
        found = (
            await self.session.execute(
                select(TutorStudentModel.id).where(
                    TutorStudentModel.tutor_id == tutor_id,
                    TutorStudentModel.student_id == student_id,
                )
            )
        ).scalar_one_or_none()
        return found is not None

    async def list_by_tutor(
        self, tutor_id: UserId, status: StudentStatus | None, limit: int, offset: int
    ) -> list[TutorStudent]:
        models = (
            (
                await self.session.execute(
                    select(TutorStudentModel)
                    .where(*_student_filters(tutor_id, status))
                    .order_by(TutorStudentModel.created_at.desc())
                    .limit(limit)
                    .offset(offset)
                )
            )
            .scalars()
            .all()
        )
        return [tutor_student_mapper.to_domain(model) for model in models]

    async def count_by_tutor(self, tutor_id: UserId, status: StudentStatus | None) -> int:
        return (
            await self.session.execute(
                select(func.count())
                .select_from(TutorStudentModel)
                .where(*_student_filters(tutor_id, status))
            )
        ).scalar_one()

    async def list_ids_by_student(
        self, student_id: UserId, status: StudentStatus | None
    ) -> list[TutorStudentId]:
        query = select(TutorStudentModel.id).where(TutorStudentModel.student_id == student_id)
        if status is not None:
            query = query.where(TutorStudentModel.status == status.value)
        ids = (await self.session.execute(query)).scalars().all()
        return [TutorStudentId(id) for id in ids]


def _invitation_filters(
    tutor_id: UserId, status: InvitationStatus | None
) -> list[ColumnElement[bool]]:
    filters: list[ColumnElement[bool]] = [StudentInvitationModel.tutor_id == tutor_id]
    if status is not None:
        filters.append(StudentInvitationModel.status == status.value)
    return filters


class SqlAlchemyStudentInvitationRepository(StudentInvitationRepository):
    def __init__(self, session: AsyncSession) -> None:
        self.session = session

    async def create(self, invitation: StudentInvitation) -> None:
        await self.session.execute(
            insert(StudentInvitationModel).values(**student_invitation_mapper.to_dict(invitation))
        )

    async def update(self, invitation: StudentInvitation) -> None:
        values = student_invitation_mapper.to_dict(invitation)
        await self.session.execute(
            update(StudentInvitationModel)
            .where(StudentInvitationModel.id == values.pop("id"))
            .values(**values)
        )

    async def get_by_id(self, invitation_id: StudentInvitationId) -> StudentInvitation | None:
        model = await self.session.get(StudentInvitationModel, invitation_id)
        return student_invitation_mapper.to_domain(model) if model else None

    async def get_for_tutor(
        self, tutor_id: UserId, invitation_id: StudentInvitationId
    ) -> StudentInvitation:
        model = await self.session.scalar(
            select(StudentInvitationModel).where(
                StudentInvitationModel.id == invitation_id,
                StudentInvitationModel.tutor_id == tutor_id,
            )
        )
        if model is None:
            raise ResourceNotFoundError("StudentInvitation", invitation_id)
        return student_invitation_mapper.to_domain(model)

    async def get_by_token_hash(self, token_hash: str) -> StudentInvitation | None:
        model = (
            await self.session.execute(
                select(StudentInvitationModel).where(
                    StudentInvitationModel.token_hash == token_hash
                )
            )
        ).scalar_one_or_none()
        return student_invitation_mapper.to_domain(model) if model else None

    async def get_pending(self, tutor_id: UserId, email: str) -> StudentInvitation | None:
        model = (
            await self.session.execute(
                select(StudentInvitationModel).where(
                    StudentInvitationModel.tutor_id == tutor_id,
                    StudentInvitationModel.email == email,
                    StudentInvitationModel.status == InvitationStatus.PENDING.value,
                )
            )
        ).scalar_one_or_none()
        return student_invitation_mapper.to_domain(model) if model else None

    async def list_by_tutor(
        self, tutor_id: UserId, status: InvitationStatus | None, limit: int, offset: int
    ) -> list[StudentInvitation]:
        models = (
            (
                await self.session.execute(
                    select(StudentInvitationModel)
                    .where(*_invitation_filters(tutor_id, status))
                    .order_by(StudentInvitationModel.created_at.desc())
                    .limit(limit)
                    .offset(offset)
                )
            )
            .scalars()
            .all()
        )
        return [student_invitation_mapper.to_domain(model) for model in models]

    async def count_by_tutor(self, tutor_id: UserId, status: InvitationStatus | None) -> int:
        return (
            await self.session.execute(
                select(func.count())
                .select_from(StudentInvitationModel)
                .where(*_invitation_filters(tutor_id, status))
            )
        ).scalar_one()
