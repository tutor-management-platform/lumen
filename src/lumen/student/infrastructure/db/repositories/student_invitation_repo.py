from sqlalchemy import ColumnElement, func, insert, select, update
from sqlalchemy.ext.asyncio import AsyncSession

from lumen.shared.domain.ids import StudentInvitationId, UserId
from lumen.student.domain.entities import StudentInvitation
from lumen.student.domain.enums import InvitationStatus
from lumen.student.domain.interfaces.repositories import StudentInvitationRepository
from lumen.student.infrastructure.db.mappers import student_invitation_mapper
from lumen.student.infrastructure.db.models import StudentInvitationModel


def _filters(tutor_id: UserId, status: InvitationStatus | None) -> list[ColumnElement[bool]]:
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
                    .where(*_filters(tutor_id, status))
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
                .where(*_filters(tutor_id, status))
            )
        ).scalar_one()
