from datetime import date
from decimal import Decimal
from typing import Self

from lumen.core.schemas.base import BaseSchema
from lumen.finance.domain.value_objects import MonthlyFigure


class MonthlyFigureResponse(BaseSchema):
    month: date
    currency: str
    earned: Decimal
    received: Decimal

    @classmethod
    def of(cls, figure: MonthlyFigure) -> Self:
        return cls(
            month=figure.month,
            currency=figure.currency,
            earned=figure.earned,
            received=figure.received,
        )
