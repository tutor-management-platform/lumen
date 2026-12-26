from datetime import UTC, datetime

import pytest
from pydantic import ValidationError

from lumen.workspace.domain.homework import HomeworkStatus

PAST = datetime(2020, 1, 1, tzinfo=UTC)


class TestUpdate:
    # GIVEN a homework that was changed long ago
    # WHEN all its fields are updated
    # THEN it has the new values and a new time of the last change
    def test_writes_every_field(self, homework):
        due_date = datetime(2026, 12, 31, tzinfo=UTC)
        homework.updated_at = PAST

        homework.update(
            title="New Title",
            description="Read chapter 2",
            due_date=due_date,
            status=HomeworkStatus.IN_PROGRESS,
        )

        assert (homework.title, homework.description, homework.due_date, homework.status) == (
            "New Title",
            "Read chapter 2",
            due_date,
            HomeworkStatus.IN_PROGRESS,
        )
        assert homework.updated_at > PAST

    # GIVEN a homework
    # WHEN its due date is changed to a time without a timezone
    # THEN the change is refused
    def test_rejects_a_due_date_without_a_timezone(self, homework):
        with pytest.raises(ValidationError):
            homework.update(
                homework.title,
                homework.description,
                datetime(2026, 12, 31, 18, 0),
                homework.status,
            )


class TestEquality:
    # GIVEN two homeworks with one id and different texts, and one more homework
    # WHEN they are compared
    # THEN the first two are equal and have the same hash, and the other one is different
    def test_compares_and_hashes_on_the_id_alone(self, homework, make_homework):
        same_id = make_homework(id=homework.id, title="Different", description="Different")
        other = make_homework()

        assert (same_id, hash(same_id)) == (homework, hash(homework))
        assert homework != other
        assert homework != "not a homework"
