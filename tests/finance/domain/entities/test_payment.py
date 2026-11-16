from decimal import Decimal

import pytest
from pydantic import ValidationError

from lumen.shared.domain.value_objects import Money


class TestPayment:
    def test_rejects_a_zero_amount(self, make_payment):
        with pytest.raises(ValidationError, match="positive"):
            make_payment(amount=Money(amount=Decimal(0), currency="PLN"))

    def test_strips_the_note(self, make_payment):
        assert make_payment(note="  for November  ").note == "for November"

    def test_rejects_a_note_over_the_limit(self, make_payment):
        with pytest.raises(ValidationError):
            make_payment(note="x" * 1001)

    def test_is_equal_by_id(self, payment):
        assert payment == payment.model_copy(update={"note": "changed"})
