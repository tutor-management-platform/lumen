from datetime import date
from decimal import Decimal

from pydantic import BaseModel, ConfigDict


class MonthTotal(BaseModel):
    model_config = ConfigDict(frozen=True)

    month: date
    currency: str
    amount: Decimal


class MonthlyFigure(BaseModel):
    model_config = ConfigDict(frozen=True)

    month: date
    currency: str
    earned: Decimal = Decimal(0)
    received: Decimal = Decimal(0)
