from lumen.core.db.uow import UnitOfWork
from lumen.core.errors import InvalidInputError
from lumen.core.usecase import UseCase
from lumen.finance.application.dto import RecordPaymentCommand
from lumen.finance.domain.entities import Payment
from lumen.finance.domain.interfaces.repositories import PaymentRepository
from lumen.identity.domain.entities import User
from lumen.shared.domain.ids import TutorStudentId, UserId
from lumen.shared.domain.mixins import utcnow
from lumen.student.application.dto import StudentEntry


class RecordPaymentUseCase:
    def __init__(
        self,
        uow: UnitOfWork,
        payment_repo: PaymentRepository,
        get_student: UseCase[[UserId, TutorStudentId], StudentEntry],
        get_user: UseCase[[UserId], User],
    ) -> None:
        self.uow = uow
        self.payment_repo = payment_repo
        self.get_student = get_student
        self.get_user = get_user

    async def __call__(self, tutor_id: UserId, command: RecordPaymentCommand) -> Payment:
        await self.get_student(tutor_id, command.tutor_student_id)
        tutor = await self.get_user(tutor_id)
        if command.paid_on > utcnow().astimezone(tutor.timezone).date():
            raise InvalidInputError("Payment date must not be in the future")

        payment = Payment(tutor_id=tutor_id, **command.model_dump())
        await self.payment_repo.create(payment)
        await self.uow.commit()
        return payment
