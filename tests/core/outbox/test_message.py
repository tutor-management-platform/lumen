from datetime import timedelta
from uuid import uuid4

import pytest

from lumen.core.outbox import OutboxMessage, OutboxStatus
from lumen.core.outbox.message import MAX_ATTEMPTS
from lumen.shared.domain.mixins import utcnow


@pytest.fixture
def message() -> OutboxMessage:
    return OutboxMessage(
        id=1,
        type="Pinged",
        aggregate_id=uuid4(),
        payload={},
        status=OutboxStatus.PROCESSING,
        attempts=0,
        next_attempt_at=utcnow(),
        last_error=None,
    )


class TestFail:
    # GIVEN a message that is being processed
    # WHEN its handling fails
    # THEN the attempt and the error are recorded, and the message waits for a retry
    def test_records_the_error(self, message):
        message.fail("Google answered 503")

        assert message.attempts == 1
        assert message.last_error == "Google answered 503"
        assert message.status is OutboxStatus.PENDING

    # GIVEN a message that already failed several times
    # WHEN its handling fails again
    # THEN the delay before the next attempt is twice as long as the one before
    @pytest.mark.parametrize(
        ("failures", "delay"),
        [(1, timedelta(minutes=1)), (2, timedelta(minutes=2)), (4, timedelta(minutes=8))],
    )
    def test_doubles_the_delay_after_each_failure(self, message, failures, delay):
        for _ in range(failures - 1):
            message.fail("Google answered 503")

        before = utcnow()
        message.fail("Google answered 503")

        assert before + delay <= message.next_attempt_at <= utcnow() + delay

    # GIVEN a message with attempts left
    # WHEN its handling fails each time
    # THEN it still waits for a retry
    def test_keeps_retrying_while_attempts_are_left(self, message):
        for _ in range(MAX_ATTEMPTS - 1):
            message.fail("Google answered 503")

        assert message.status is OutboxStatus.PENDING

    # GIVEN a message with the largest number of attempts
    # WHEN its handling fails each time
    # THEN it is dead and is not tried again
    def test_gives_up_after_the_last_attempt(self, message):
        for _ in range(MAX_ATTEMPTS):
            message.fail("Google answered 503")

        assert message.status is OutboxStatus.DEAD


class TestLastAttempt:
    # GIVEN a message with one attempt left
    # WHEN it is asked whether this attempt is the last
    # THEN the answer is yes
    def test_the_attempt_before_giving_up_is_the_last(self, message):
        message.attempts = MAX_ATTEMPTS - 1

        assert message.is_last_attempt is True

    # GIVEN a message with two attempts left
    # WHEN it is asked whether this attempt is the last
    # THEN the answer is no
    def test_an_earlier_attempt_is_not_the_last(self, message):
        message.attempts = MAX_ATTEMPTS - 2

        assert message.is_last_attempt is False
