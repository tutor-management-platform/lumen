from decimal import Decimal
from typing import Annotated, Self

from pydantic import BaseModel, ConfigDict, Field, StringConstraints, model_validator

from lumen.shared.domain.value_objects.currencies import ISO_4217_CODES

MAX_DECIMAL_PLACES = 2

CurrencyCode = Annotated[
    str, StringConstraints(strip_whitespace=True, to_upper=True, min_length=3, max_length=3)
]


class Money(BaseModel):
    model_config = ConfigDict(frozen=True)

    amount: Decimal = Field(ge=0, allow_inf_nan=False, decimal_places=MAX_DECIMAL_PLACES)
    currency: CurrencyCode

    @model_validator(mode="after")
    def _check_currency(self) -> Self:
        if self.currency not in ISO_4217_CODES:
            raise ValueError(f"Invalid currency code: {self.currency}")
        return self

    def __str__(self) -> str:
        return f"{self.amount} {self.currency}"
