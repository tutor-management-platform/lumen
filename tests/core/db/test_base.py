from datetime import UTC, datetime
from decimal import Decimal

import pytest
from sqlalchemy.exc import IntegrityError

from lumen.identity.infrastructure.models import UserModel
from lumen.scheduling.infrastructure.models import LessonModel, LessonSeriesModel
from lumen.student.infrastructure.models import TutorStudentModel
from lumen.workspace.infrastructure.models import WorkspaceModel

START = datetime(2026, 9, 1, 17, 0, tzinfo=UTC)

priced_tables = pytest.mark.parametrize(
    ("model", "column"),
    [
        (WorkspaceModel, "lesson_price"),
        (LessonModel, "price"),
        (LessonSeriesModel, "price"),
        (TutorStudentModel, "custom_lesson_price"),
    ],
    ids=lambda value: getattr(value, "__tablename__", ""),
)


@pytest.fixture
async def make_row(session):
    tutor = UserModel(email="tutor@lumen.io", full_name="Ada Lovelace", role="TUTOR")
    student = UserModel(email="student@lumen.io", full_name="Bob Byron", role="STUDENT")
    session.add_all([tutor, student])
    await session.flush()
    required = {
        WorkspaceModel: {"name": "Math"},
        LessonModel: {"scheduled_start": START, "duration_minutes": 60},
        LessonSeriesModel: {
            "rrule": "FREQ=WEEKLY;BYDAY=TU",
            "dtstart": START,
            "timezone": "Europe/Warsaw",
            "duration_minutes": 60,
        },
        TutorStudentModel: {"student_id": student.id},
    }

    def build(model, **price):
        return model(tutor_id=tutor.id, **required[model], **price)

    return build


class TestPriceCheck:
    # GIVEN a price without a currency, a currency without a price or a negative price
    # WHEN a row of a table with a price is stored with it
    # THEN the database refuses it
    @priced_tables
    @pytest.mark.parametrize(
        ("price", "currency"),
        [(Decimal(100), None), (None, "PLN"), (Decimal("-0.01"), "PLN")],
        ids=["no-currency", "no-price", "negative"],
    )
    async def test_refuses_a_broken_price(self, session, make_row, model, column, price, currency):
        session.add(make_row(model, **{column: price, "currency": currency}))

        with pytest.raises(IntegrityError, match=f"chk_{model.__tablename__}_{column}"):
            await session.flush()

    # GIVEN a price of zero with a currency, or neither of them
    # WHEN a row of a table with a price is stored with it
    # THEN the database accepts it
    @priced_tables
    @pytest.mark.parametrize(
        ("price", "currency"), [(Decimal(0), "PLN"), (None, None)], ids=["zero", "empty"]
    )
    async def test_accepts_a_free_and_an_empty_price(
        self, session, make_row, model, column, price, currency
    ):
        session.add(make_row(model, **{column: price, "currency": currency}))

        await session.flush()
