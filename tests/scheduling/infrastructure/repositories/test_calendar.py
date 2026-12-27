from datetime import timedelta
from uuid import UUID

import pytest

from lumen.scheduling.infrastructure.models import CalendarEventModel, CalendarSeriesEventModel
from lumen.scheduling.infrastructure.repositories.calendar import (
    SqlAlchemyCalendarEventRepository,
    SqlAlchemyCalendarSyncRepository,
)

from ..conftest import SCHEDULED_START

CALENDAR_ID = "lumen@group.calendar.google.com"
NEW_CALENDAR_ID = "fresh@group.calendar.google.com"


@pytest.fixture
def sync(session) -> SqlAlchemyCalendarSyncRepository:
    return SqlAlchemyCalendarSyncRepository(session)


class TestTutorCalendar:
    # GIVEN a tutor who never had a calendar
    # WHEN the calendar is read
    # THEN there is neither a known nor an active one
    async def test_knows_no_calendar_for_a_new_tutor(self, sync, tutor_id):
        assert await sync.get_calendar(tutor_id) is None
        assert await sync.get_active_calendar(tutor_id) is None

    # GIVEN a tutor without a calendar
    # WHEN a calendar is activated
    # THEN it is both known and active
    async def test_activates_the_calendar(self, sync, tutor_id):
        await sync.activate(tutor_id, CALENDAR_ID)

        assert await sync.get_calendar(tutor_id) == CALENDAR_ID
        assert await sync.get_active_calendar(tutor_id) == CALENDAR_ID

    # GIVEN a tutor with an active calendar
    # WHEN another calendar is activated
    # THEN the new one is active
    async def test_replaces_the_calendar(self, sync, tutor_id):
        await sync.activate(tutor_id, CALENDAR_ID)

        await sync.activate(tutor_id, NEW_CALENDAR_ID)

        assert await sync.get_active_calendar(tutor_id) == NEW_CALENDAR_ID

    # GIVEN a tutor with an active calendar
    # WHEN the sync is paused
    # THEN the calendar is still known but no longer active
    async def test_keeps_the_calendar_of_a_paused_tutor(self, sync, tutor_id):
        await sync.activate(tutor_id, CALENDAR_ID)

        await sync.pause(tutor_id)

        assert await sync.get_calendar(tutor_id) == CALENDAR_ID
        assert await sync.get_active_calendar(tutor_id) is None

    # GIVEN a tutor whose sync is paused
    # WHEN the same calendar is activated again
    # THEN it is active
    async def test_resumes_a_paused_tutor(self, sync, tutor_id):
        await sync.activate(tutor_id, CALENDAR_ID)
        await sync.pause(tutor_id)

        await sync.activate(tutor_id, CALENDAR_ID)

        assert await sync.get_active_calendar(tutor_id) == CALENDAR_ID

    # GIVEN two tutors with active calendars
    # WHEN the sync of one of them is paused
    # THEN the calendar of the other stays active
    async def test_pauses_only_one_tutor(self, sync, tutor_id, other_tutor_id):
        await sync.activate(tutor_id, CALENDAR_ID)
        await sync.activate(other_tutor_id, NEW_CALENDAR_ID)

        await sync.pause(other_tutor_id)

        assert await sync.get_active_calendar(tutor_id) == CALENDAR_ID

    # GIVEN two tutors with active calendars
    # WHEN the calendar of one of them is deleted
    # THEN it is forgotten, and the calendar of the other stays
    async def test_forgets_the_calendar(self, sync, tutor_id, other_tutor_id):
        await sync.activate(tutor_id, CALENDAR_ID)
        await sync.activate(other_tutor_id, NEW_CALENDAR_ID)

        await sync.delete_calendar(tutor_id, CALENDAR_ID)

        assert await sync.get_calendar(tutor_id) is None
        assert await sync.get_calendar(other_tutor_id) == NEW_CALENDAR_ID

    # GIVEN a tutor whose calendar was already replaced by a new one
    # WHEN the old calendar is deleted
    # THEN the new one stays active
    async def test_keeps_a_calendar_that_replaced_the_missing_one(self, sync, tutor_id):
        await sync.activate(tutor_id, NEW_CALENDAR_ID)

        await sync.delete_calendar(tutor_id, CALENDAR_ID)

        assert await sync.get_active_calendar(tutor_id) == NEW_CALENDAR_ID


class TestEvent:
    @pytest.fixture(params=["lesson", "series"])
    def owner(self, request) -> str:
        return request.param

    @pytest.fixture
    def events(self, session, owner) -> SqlAlchemyCalendarEventRepository:
        if owner == "lesson":
            return SqlAlchemyCalendarEventRepository(session, CalendarEventModel.lesson_id)
        return SqlAlchemyCalendarEventRepository(session, CalendarSeriesEventModel.series_id)

    @pytest.fixture
    async def owner_ids(self, owner, lessons, series_repo, make_lesson, make_series) -> list[UUID]:
        if owner == "lesson":
            stored = [
                make_lesson(scheduled_start=SCHEDULED_START + timedelta(days=n)) for n in range(2)
            ]
            await lessons.create_many(stored)
        else:
            stored = [make_series(), make_series()]
            for series in stored:
                await series_repo.create(series)
        return [item.id for item in stored]

    @pytest.fixture
    def delete_owner(self, owner, lessons, series_repo):
        return lessons.delete if owner == "lesson" else series_repo.delete_if_empty

    # GIVEN two lessons or two series, one of them with a saved event
    # WHEN the calendars of their events are read
    # THEN the saved calendar is read back, and the other one has none
    async def test_remembers_the_calendar_of_the_event(self, events, owner_ids):
        synced, new = owner_ids

        await events.save(synced, CALENDAR_ID)

        assert await events.get_calendar(synced) == CALENDAR_ID
        assert await events.get_calendar(new) is None

    # GIVEN two lessons or two series with events in one calendar
    # WHEN one of the events is saved in another calendar
    # THEN the new calendar is read back, and the other event stays in the old one
    async def test_moves_the_event_to_a_new_calendar(self, events, owner_ids):
        moved, untouched = owner_ids
        await events.save(moved, CALENDAR_ID)
        await events.save(untouched, CALENDAR_ID)

        await events.save(moved, NEW_CALENDAR_ID)

        assert await events.get_calendar(moved) == NEW_CALENDAR_ID
        assert await events.get_calendar(untouched) == CALENDAR_ID

    # GIVEN two lessons or two series with saved events
    # WHEN one of the events is deleted
    # THEN it is forgotten, and the other one stays
    async def test_forgets_only_the_given_event(self, events, owner_ids):
        forgotten, kept = owner_ids
        await events.save(forgotten, CALENDAR_ID)
        await events.save(kept, CALENDAR_ID)

        await events.delete(forgotten)

        assert await events.get_calendar(forgotten) is None
        assert await events.get_calendar(kept) == CALENDAR_ID

    # GIVEN a lesson or a series with a saved event
    # WHEN the lesson or the series is deleted
    # THEN the event is forgotten too
    async def test_is_removed_together_with_its_owner(self, events, owner_ids, delete_owner):
        await events.save(owner_ids[0], CALENDAR_ID)

        await delete_owner(owner_ids[0])

        assert await events.get_calendar(owner_ids[0]) is None
