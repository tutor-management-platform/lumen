import pytest

from lumen.scheduling.infrastructure.repositories.calendar import SqlAlchemyCalendarSyncRepository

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


class TestLessonEvent:
    # GIVEN a lesson that was never synced
    # WHEN the calendar of its event is read
    # THEN there is none
    async def test_knows_no_event_for_a_new_lesson(self, sync, lessons, lesson):
        await lessons.create(lesson)

        assert await sync.get_event_calendar(lesson.id) is None

    # GIVEN a stored lesson
    # WHEN its event is saved in a calendar
    # THEN this calendar is read back
    async def test_remembers_the_calendar_of_the_event(self, sync, lessons, lesson):
        await lessons.create(lesson)

        await sync.save_event(lesson.id, CALENDAR_ID)

        assert await sync.get_event_calendar(lesson.id) == CALENDAR_ID

    # GIVEN a lesson with an event in one calendar
    # WHEN the event is saved in another calendar
    # THEN the new calendar is read back
    async def test_moves_the_event_to_a_new_calendar(self, sync, lessons, lesson):
        await lessons.create(lesson)
        await sync.save_event(lesson.id, CALENDAR_ID)

        await sync.save_event(lesson.id, NEW_CALENDAR_ID)

        assert await sync.get_event_calendar(lesson.id) == NEW_CALENDAR_ID

    # GIVEN a lesson with a saved event
    # WHEN the event is deleted
    # THEN the lesson has no event
    async def test_forgets_the_event(self, sync, lessons, lesson):
        await lessons.create(lesson)
        await sync.save_event(lesson.id, CALENDAR_ID)

        await sync.delete_event(lesson.id)

        assert await sync.get_event_calendar(lesson.id) is None

    # GIVEN a lesson with a saved event
    # WHEN the lesson is deleted
    # THEN the event is forgotten too
    async def test_is_removed_together_with_its_lesson(self, sync, lessons, lesson):
        await lessons.create(lesson)
        await sync.save_event(lesson.id, CALENDAR_ID)

        await lessons.delete(lesson.id)

        assert await sync.get_event_calendar(lesson.id) is None
