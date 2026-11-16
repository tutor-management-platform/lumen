from datetime import date
from decimal import Decimal
from uuid import uuid4

import pytest

from lumen.finance.domain.entities import Payment
from lumen.finance.domain.enums import PaymentMethod
from lumen.shared.domain.ids import TutorStudentId, UserId
from lumen.shared.domain.value_objects import Money


@pytest.fixture
def tutor_id() -> UserId:
    return UserId(uuid4())


@pytest.fixture
def other_tutor_id() -> UserId:
    return UserId(uuid4())


@pytest.fixture
def tutor_student_id() -> TutorStudentId:
    return TutorStudentId(uuid4())


@pytest.fixture
def make_payment(tutor_id, tutor_student_id):
    def build(**overrides) -> Payment:
        defaults = {
            "tutor_id": tutor_id,
            "tutor_student_id": tutor_student_id,
            "amount": Money(amount=Decimal("90.00"), currency="PLN"),
            "method": PaymentMethod.CASH,
            "paid_on": date(2026, 11, 5),
        }
        return Payment(**(defaults | overrides))

    return build


@pytest.fixture
def payment(make_payment) -> Payment:
    return make_payment()
