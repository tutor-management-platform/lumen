from dataclasses import dataclass
from decimal import Decimal

from lumen.shared.domain.value_objects.currencies import ISO_4217_CODES

MAX_DECIMAL_PLACES = 2


@dataclass(frozen=True, slots=True)
class Money:
    """A non-negative amount with an ISO 4217 currency."""

    amount: Decimal
    currency: str

    def __post_init__(self) -> None:
        if not self.amount.is_finite():
            raise ValueError(f"Amount must be a finite number: {self.amount}")

        # For finite decimals the exponent is an int; NaN and infinity use a
        # string marker and are already rejected above.
        exponent = self.amount.as_tuple().exponent
        if isinstance(exponent, int) and -exponent > MAX_DECIMAL_PLACES:
            raise ValueError(f"Max {MAX_DECIMAL_PLACES} decimal places: {self.amount}")
        if self.amount < 0:
            raise ValueError(f"Amount cannot be negative: {self.amount}")

        currency = self.currency.strip().upper()
        if currency not in ISO_4217_CODES:
            raise ValueError(f"Invalid currency code: {currency}")
        object.__setattr__(self, "currency", currency)

    def __str__(self) -> str:
        return f"{self.amount} {self.currency}"
