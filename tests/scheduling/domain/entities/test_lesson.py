from datetime import UTC, datetime
from decimal import Decimal
from uuid import uuid4

import pytest

from lumen.scheduling.domain.entities import LessonStatus
from lumen.shared.domain.ids import WorkspaceId
from lumen.shared.domain.value_objects import Money

MOVED_START = datetime(2026, 9, 2, 9, 0, tzinfo=UTC)
PRICE = Money(amount=Decimal("150.00"), currency="PLN")


@pytest.fixture
def unchanged(lesson) -> dict:
    return {
        "workspace_id": lesson.workspace_id,
        "title": lesson.title,
        "description": lesson.description,
        "meeting_url": lesson.meeting_url,
        "scheduled_start": lesson.scheduled_start,
        "duration_minutes": lesson.duration_minutes,
        "price": lesson.price,
    }


class TestUpdate:
    def test_writes_every_field(self, lesson, unchanged):
        workspace_id = WorkspaceId(uuid4())

        lesson.update(
            **(
                unchanged
                | {
                    "workspace_id": workspace_id,
                    "title": "Past simple",
                    "description": "Bring the workbook",
                    "meeting_url": "https://meet.lumen.io/abc",
                    "scheduled_start": MOVED_START,
                    "duration_minutes": 90,
                    "price": PRICE,
                }
            )
        )

        assert lesson.workspace_id == workspace_id
        assert lesson.title == "Past simple"
        assert lesson.description == "Bring the workbook"
        assert lesson.meeting_url == "https://meet.lumen.io/abc"
        assert lesson.scheduled_start == MOVED_START
        assert lesson.duration_minutes == 90
        assert lesson.price == PRICE

    def test_bumps_the_update_timestamp(self, lesson, unchanged):
        before = lesson.updated_at

        lesson.update(**(unchanged | {"title": "Past simple"}))

        assert lesson.updated_at > before

    def test_leaves_the_status_alone(self, lesson, unchanged):
        lesson.update(**(unchanged | {"title": "Past simple"}))

        assert lesson.status is LessonStatus.SCHEDULED


class TestUpdateWithGoogleMeet:
    @pytest.fixture
    def lesson(self, make_lesson):
        return make_lesson(
            meeting_url="https://meet.google.com/abc-mnop-xyz",
            google_meet_space="spaces/jQCFfuBOdN5z",
        )

    @pytest.mark.parametrize("meeting_url", ["https://meet.lumen.io/abc", None])
    def test_forgets_the_meet_space_once_the_link_changes(self, lesson, unchanged, meeting_url):
        lesson.update(**(unchanged | {"meeting_url": meeting_url}))

        assert lesson.google_meet_space is None

    def test_keeps_the_meet_space_while_the_link_stays(self, lesson, unchanged):
        lesson.update(**(unchanged | {"title": "Past simple"}))

        assert lesson.google_meet_space == "spaces/jQCFfuBOdN5z"

    def test_remembers_the_space_of_a_new_generated_link(self, lesson, unchanged):
        lesson.update(
            **(unchanged | {"meeting_url": "https://meet.google.com/xyz-abcd-efg"}),
            google_meet_space="spaces/Kq2mWd9xT1",
        )

        assert lesson.google_meet_space == "spaces/Kq2mWd9xT1"

    def test_ignores_a_space_while_the_link_stays(self, lesson, unchanged):
        lesson.update(**unchanged, google_meet_space="spaces/Kq2mWd9xT1")

        assert lesson.google_meet_space == "spaces/jQCFfuBOdN5z"

    def test_ignores_a_space_without_a_link(self, lesson, unchanged):
        lesson.update(**(unchanged | {"meeting_url": None}), google_meet_space="spaces/Kq2mWd9xT1")

        assert lesson.google_meet_space is None


class TestAssignment:
    @pytest.mark.parametrize("title", ["", "   ", "x" * 256])
    def test_rejects_an_unusable_title(self, lesson, title):
        with pytest.raises(ValueError, match="title"):
            lesson.title = title

    @pytest.mark.parametrize("duration", [0, -30])
    def test_rejects_a_non_positive_duration(self, lesson, duration):
        with pytest.raises(ValueError, match="duration_minutes"):
            lesson.duration_minutes = duration

    def test_rejects_a_naive_scheduled_start(self, lesson):
        with pytest.raises(ValueError, match="scheduled_start"):
            lesson.scheduled_start = MOVED_START.replace(tzinfo=None)
