from decimal import Decimal

import pytest
from pydantic import ValidationError

from lumen.shared.domain.value_objects import Money


class TestPayment:
    # GIVEN an amount of zero
    # WHEN a payment is created with it
    # THEN the amount is refused because it has to be positive
    def test_rejects_a_zero_amount(self, make_payment):
        with pytest.raises(ValidationError, match="positive"):
            make_payment(amount=Money(amount=Decimal(0), currency="PLN"))

    # GIVEN a note with spaces around it
    # WHEN a payment is created with it
    # THEN the note is kept without these spaces
    def test_strips_the_note(self, make_payment):
        assert make_payment(note="  for November  ").note == "for November"

    # GIVEN a note of 1001 characters
    # WHEN a payment is created with it
    # THEN the note is refused
    def test_rejects_a_note_over_the_limit(self, make_payment):
        with pytest.raises(ValidationError):
            make_payment(note="x" * 1001)

    # GIVEN a payment and its copy with another note
    # WHEN they are compared
    # THEN they are equal because they have the same id
    def test_is_equal_by_id(self, payment):
        assert payment == payment.model_copy(update={"note": "changed"})
