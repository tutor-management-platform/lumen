from datetime import UTC, datetime

import pytest
from pydantic import ValidationError

from lumen.workspace.domain.enums.homework_status import HomeworkStatus

PAST = datetime(2020, 1, 1, tzinfo=UTC)


class TestUpdate:
    def test_writes_the_fields_sent_and_keeps_the_ones_left_as_none(self, homework):
        due_date = datetime(2026, 12, 31, tzinfo=UTC)
        homework.updated_at = PAST

        homework.update(
            title="New Title",
            description=None,
            due_date=due_date,
            status=HomeworkStatus.IN_PROGRESS,
        )

        assert (homework.title, homework.description, homework.due_date, homework.status) == (
            "New Title",
            "Solve equations",
            due_date,
            HomeworkStatus.IN_PROGRESS,
        )
        assert homework.updated_at > PAST

    def test_rejects_a_due_date_without_a_timezone(self, homework):
        with pytest.raises(ValidationError):
            homework.update(None, None, datetime(2026, 12, 31, 18, 0), None)


class TestEquality:
    def test_compares_and_hashes_on_the_id_alone(self, homework, make_homework):
        same_id = make_homework(id=homework.id, title="Different", description="Different")
        other = make_homework()

        assert (same_id, hash(same_id)) == (homework, hash(homework))
        assert homework != other
        assert homework != "not a homework"
