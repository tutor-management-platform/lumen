from lumen.core.db.uow import UnitOfWork
from lumen.core.errors import InvalidInputError, ResourceNotFoundError
from lumen.core.usecase import UseCase
from lumen.finance.application.dto import RecordPaymentCommand
from lumen.finance.domain.entities import Payment
from lumen.finance.domain.interfaces.repositories import PaymentRepository
from lumen.identity.domain.interfaces.repositories import UserRepository
from lumen.shared.domain.ids import TutorStudentId, UserId
from lumen.shared.domain.mixins import utcnow
from lumen.student.application.dto import StudentEntry


class RecordPaymentUseCase:
    def __init__(
        self,
        uow: UnitOfWork,
        payment_repo: PaymentRepository,
        get_student: UseCase[[UserId, TutorStudentId], StudentEntry],
        user_repo: UserRepository,
    ) -> None:
        self.uow = uow
        self.payment_repo = payment_repo
        self.get_student = get_student
        self.user_repo = user_repo

    async def __call__(self, tutor_id: UserId, command: RecordPaymentCommand) -> Payment:
        await self.get_student(tutor_id, command.tutor_student_id)
        tutor = await self.user_repo.get_by_id(tutor_id)
        if tutor is None:
            raise ResourceNotFoundError("User", tutor_id)
        if command.paid_on > utcnow().astimezone(tutor.timezone).date():
            raise InvalidInputError("Payment date must not be in the future")

        payment = Payment(tutor_id=tutor_id, **command.model_dump())
        await self.payment_repo.create(payment)
        await self.uow.commit()
        return payment
