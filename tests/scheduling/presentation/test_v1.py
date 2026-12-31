from datetime import date, datetime, timedelta
from uuid import UUID, uuid4

import pytest
import sqlalchemy as sa
from sqlalchemy.ext.asyncio import AsyncSession

from lumen.core.db.session import get_engine
from lumen.identity.application.ports import ProviderAccessToken
from lumen.identity.domain.oauth import OAuthConnection, OAuthProvider
from lumen.identity.infrastructure.repositories import SqlAlchemyOAuthConnectionRepository
from lumen.identity.infrastructure.security import FernetTokenEncryptor
from lumen.identity.presentation.dependencies.integrations import (
    get_token_refreshers,
    get_token_revokers,
)
from lumen.scheduling.application.ports import Meeting
from lumen.scheduling.domain.lesson import MeetingPlatform
from lumen.scheduling.infrastructure.repositories.lesson import SqlAlchemyLessonRepository
from lumen.scheduling.presentation.dependencies import (
    get_google_meet_provider,
    get_zoom_meeting_provider,
)
from lumen.shared.domain.mixins import utcnow
from lumen.shared.errors import ExternalServiceError, InvalidGrantError

SCHEDULED_START = "2099-09-01T17:00:00Z"
ABSENT_MARK = {"status": "ABSENT", "chargeable": False, "notified": True}


def error_body(response) -> dict:
    body = response.json()
    del body["timestamp"]
    return body


@pytest.fixture
def payload() -> dict:
    return {"scheduledStart": SCHEDULED_START, "durationMinutes": 60}


@pytest.fixture
async def workspace(client, signed_in) -> dict:
    return (await client.post("/api/v1/workspaces", json={"name": "Math"})).json()["data"]


@pytest.fixture
async def lesson(client, signed_in, payload) -> dict:
    return (await client.post("/api/v1/lessons", json=payload)).json()["data"]


class TestCreateLesson:
    # GIVEN a signed-in tutor
    # WHEN the tutor creates a lesson with only a start and a duration
    # THEN the API returns a scheduled lesson, and its other fields are null
    async def test_creates_a_standalone_lesson(self, client, signed_in, payload):
        response = await client.post("/api/v1/lessons", json=payload)

        assert response.status_code == 201
        body = response.json()["data"]
        assert body["workspaceId"] is None
        assert body["durationMinutes"] == 60
        assert body["status"] == "SCHEDULED"
        assert body["scheduledStart"] == SCHEDULED_START
        assert body["title"] is None
        assert body["description"] is None
        assert body["meetingUrl"] is None
        assert body["price"] is None
        assert body["currency"] is None
        assert body["createdAt"].endswith("Z")
        assert body["updatedAt"].endswith("Z")

    # GIVEN a class of the tutor
    # WHEN the tutor creates a lesson with the class and all optional fields
    # THEN the API returns all of them
    async def test_keeps_the_optional_fields(self, client, workspace, payload):
        response = await client.post(
            "/api/v1/lessons",
            json=payload
            | {
                "workspaceId": workspace["id"],
                "title": "Past simple",
                "description": "Bring the workbook",
                "meetingUrl": "https://meet.lumen.io/abc",
                "price": "150.00",
                "currency": "PLN",
            },
        )

        body = response.json()["data"]
        assert body["workspaceId"] == workspace["id"]
        assert body["title"] == "Past simple"
        assert body["description"] == "Bring the workbook"
        assert body["meetingUrl"] == "https://meet.lumen.io/abc"
        assert body["price"] == "150.00"
        assert body["currency"] == "PLN"

    # GIVEN a class with a price
    # WHEN the tutor creates a lesson in it without a price
    # THEN the lesson has the price of the class
    async def test_inherits_the_workspace_price(self, client, signed_in, payload):
        workspace = (
            await client.post(
                "/api/v1/workspaces",
                json={"name": "Math", "lessonPrice": "90.00", "currency": "PLN"},
            )
        ).json()["data"]

        body = (
            await client.post("/api/v1/lessons", json=payload | {"workspaceId": workspace["id"]})
        ).json()["data"]

        assert body["price"] == "90.00"
        assert body["currency"] == "PLN"

    # GIVEN an id that belongs to no class
    # WHEN the tutor creates a lesson with it
    # THEN the API answers 404
    async def test_answers_404_for_an_unknown_workspace(self, client, signed_in, payload):
        response = await client.post(
            "/api/v1/lessons", json=payload | {"workspaceId": str(uuid4())}
        )

        assert response.status_code == 404

    # GIVEN a class of the tutor
    # WHEN another tutor creates a lesson in it and in a class that does not exist
    # THEN both answers are the same 404
    async def test_hides_another_tutors_workspace(self, client, workspace, another_tutor, payload):
        for workspace_id in (workspace["id"], str(uuid4())):
            response = await client.post(
                "/api/v1/lessons", json=payload | {"workspaceId": workspace_id}
            )

            assert response.status_code == 404
            assert error_body(response) == {
                "status": 404,
                "message": f"Workspace not found: {workspace_id}",
            }

    # GIVEN a signed-in tutor
    # WHEN the tutor creates a lesson with half a price, a wrong currency, duration or start
    # THEN the API answers 400 and names the field, but no field for the rule about the price
    @pytest.mark.parametrize(
        ("change", "error"),
        [
            ({"price": "150.00"}, {"message": "price and currency must be given together"}),
            (
                {"price": "150.00", "currency": "XYZ"},
                {"field": "currency", "message": "Invalid currency code: XYZ"},
            ),
            (
                {"durationMinutes": 0},
                {"field": "durationMinutes", "message": "Input should be greater than 0"},
            ),
            (
                {"scheduledStart": "9999-12-31T23:59:59Z"},
                {
                    "field": "scheduledStart",
                    "message": "Input should be less than 2100-01-01T00:00:00Z",
                },
            ),
        ],
        ids=["price-without-currency", "unknown-currency", "zero-duration", "end-of-calendar"],
    )
    async def test_rejects_an_invalid_lesson(self, client, signed_in, payload, change, error):
        response = await client.post("/api/v1/lessons", json=payload | change)

        assert response.status_code == 400
        assert response.json()["errors"] == [error]

    # GIVEN a lesson of one hour
    # WHEN the tutor creates another one that starts in the middle of it
    # THEN the API answers 409 and names the first lesson
    async def test_rejects_a_double_booking_naming_the_lesson_in_the_way(
        self, client, lesson, payload
    ):
        response = await client.post(
            "/api/v1/lessons", json=payload | {"scheduledStart": "2099-09-01T17:30:00Z"}
        )

        assert response.status_code == 409
        assert response.json()["conflictingId"] == lesson["id"]


class TestGetLessons:
    # GIVEN a lesson inside the range and one a month later
    # WHEN the tutor lists the lessons of the range
    # THEN only the one inside is returned
    async def test_lists_the_lessons_inside_the_range(self, client, signed_in, payload):
        await client.post("/api/v1/lessons", json=payload | {"title": "Inside"})
        await client.post(
            "/api/v1/lessons", json=payload | {"scheduledStart": "2099-10-01T17:00:00Z"}
        )

        response = await client.get(
            "/api/v1/lessons", params={"from": "2099-09-01T00:00:00Z", "to": "2099-09-02T00:00:00Z"}
        )

        assert response.status_code == 200
        body = response.json()["data"]
        assert [lesson["title"] for lesson in body] == ["Inside"]

    # GIVEN two lessons of one day created in the wrong order
    # WHEN the tutor lists the lessons of the day
    # THEN they are ordered by their start
    async def test_orders_the_lessons_by_start(self, client, signed_in, payload):
        await client.post(
            "/api/v1/lessons", json=payload | {"scheduledStart": "2099-09-01T18:00:00Z"}
        )
        await client.post(
            "/api/v1/lessons", json=payload | {"scheduledStart": "2099-09-01T09:00:00Z"}
        )

        body = (
            await client.get(
                "/api/v1/lessons",
                params={"from": "2099-09-01T00:00:00Z", "to": "2099-09-02T00:00:00Z"},
            )
        ).json()["data"]

        assert [lesson["scheduledStart"] for lesson in body] == [
            "2099-09-01T09:00:00Z",
            "2099-09-01T18:00:00Z",
        ]

    # GIVEN a lesson in September
    # WHEN the tutor lists the lessons of a day in October
    # THEN the list is empty
    async def test_answers_an_empty_list_for_a_quiet_range(self, client, signed_in, payload):
        await client.post("/api/v1/lessons", json=payload)

        body = (
            await client.get(
                "/api/v1/lessons",
                params={"from": "2099-10-01T00:00:00Z", "to": "2099-10-02T00:00:00Z"},
            )
        ).json()["data"]

        assert body == []

    # GIVEN a lesson of a class and an attempt to create another one at the same time
    # WHEN the tutor filters the lessons by the class
    # THEN only the lesson of the class is returned
    async def test_filters_by_workspace(self, client, workspace, payload):
        await client.post("/api/v1/lessons", json=payload | {"workspaceId": workspace["id"]})
        await client.post("/api/v1/lessons", json=payload)

        body = (
            await client.get(
                "/api/v1/lessons",
                params={
                    "from": "2099-09-01T00:00:00Z",
                    "to": "2099-09-02T00:00:00Z",
                    "workspaceId": workspace["id"],
                },
            )
        ).json()["data"]

        assert [lesson["workspaceId"] for lesson in body] == [workspace["id"]]

    # GIVEN a lesson in a class of the tutor
    # WHEN another tutor filters the lessons by this class and by one that does not exist
    # THEN both answers are an empty list
    async def test_lists_nothing_for_another_tutors_workspace(
        self, client, group_lesson, another_tutor, payload
    ):
        await client.post("/api/v1/lessons", json=payload)

        for workspace_id in (group_lesson["workspaceId"], str(uuid4())):
            response = await client.get(
                "/api/v1/lessons",
                params={
                    "from": "2099-09-01T00:00:00Z",
                    "to": "2099-09-02T00:00:00Z",
                    "workspaceId": workspace_id,
                },
            )

            assert response.status_code == 200
            assert response.json()["data"] == []

    # GIVEN a scheduled lesson
    # WHEN the tutor filters the lessons by the status "scheduled"
    # THEN the lesson is returned
    async def test_filters_by_status(self, client, signed_in, payload):
        await client.post("/api/v1/lessons", json=payload)

        body = (
            await client.get(
                "/api/v1/lessons",
                params={
                    "from": "2099-09-01T00:00:00Z",
                    "to": "2099-09-02T00:00:00Z",
                    "status": "SCHEDULED",
                },
            )
        ).json()["data"]

        assert len(body) == 1

    # GIVEN a signed-in tutor
    # WHEN the tutor lists the lessons of a range that ends before it starts
    # THEN the API answers 400
    async def test_rejects_a_reversed_range(self, client, signed_in):
        response = await client.get(
            "/api/v1/lessons", params={"from": "2099-09-02T00:00:00Z", "to": "2099-09-01T00:00:00Z"}
        )

        assert response.status_code == 400

    # GIVEN a signed-in tutor
    # WHEN the tutor lists the lessons of a range without a time zone
    # THEN the API answers 400
    async def test_rejects_a_naive_range(self, client, signed_in):
        response = await client.get(
            "/api/v1/lessons", params={"from": "2099-09-01T00:00:00", "to": "2099-09-02T00:00:00"}
        )

        assert response.status_code == 400

    # GIVEN a lesson with a description
    # WHEN the tutor lists the lessons
    # THEN the API returns only the fields that the calendar needs
    async def test_answers_the_calendar_shape_only(self, client, signed_in, payload):
        await client.post("/api/v1/lessons", json=payload | {"description": "Bring the workbook"})

        body = (
            await client.get(
                "/api/v1/lessons",
                params={"from": "2099-09-01T00:00:00Z", "to": "2099-09-02T00:00:00Z"},
            )
        ).json()["data"]

        assert set(body[0]) == {
            "id",
            "workspaceId",
            "seriesId",
            "isSeriesException",
            "title",
            "scheduledStart",
            "durationMinutes",
            "status",
            "chargeable",
        }


class TestGetLesson:
    # GIVEN a lesson of the tutor
    # WHEN the tutor opens it by id
    # THEN the API returns the same lesson
    async def test_answers_the_lesson(self, client, lesson):
        response = await client.get(f"/api/v1/lessons/{lesson['id']}")

        assert response.status_code == 200
        assert response.json()["data"] == lesson


class TestUpdateLesson:
    # GIVEN two lessons at different times
    # WHEN the tutor moves one of them into the time of the other
    # THEN the API answers 409 and names the other lesson
    async def test_rejects_moving_onto_another_lesson(self, client, lesson, payload):
        later = (
            await client.post(
                "/api/v1/lessons", json=payload | {"scheduledStart": "2099-09-01T19:00:00Z"}
            )
        ).json()["data"]

        response = await client.patch(
            f"/api/v1/lessons/{later['id']}", json={"scheduledStart": "2099-09-01T17:15:00Z"}
        )

        assert response.status_code == 409
        assert response.json()["conflictingId"] == lesson["id"]

    # GIVEN a lesson of the tutor
    # WHEN the tutor sends a new title, duration and price
    # THEN the API returns the new values
    async def test_writes_the_fields_given(self, client, lesson):
        response = await client.patch(
            f"/api/v1/lessons/{lesson['id']}",
            json={
                "title": "Past simple",
                "durationMinutes": 90,
                "price": "150.00",
                "currency": "PLN",
            },
        )

        assert response.status_code == 200
        body = response.json()["data"]
        assert body["title"] == "Past simple"
        assert body["durationMinutes"] == 90
        assert body["price"] == "150.00"
        assert body["currency"] == "PLN"

    # GIVEN a lesson with a title
    # WHEN the tutor sends no fields
    # THEN the title, the start and the duration stay
    async def test_keeps_the_fields_left_out(self, client, lesson):
        await client.patch(f"/api/v1/lessons/{lesson['id']}", json={"title": "Past simple"})

        body = (await client.patch(f"/api/v1/lessons/{lesson['id']}", json={})).json()["data"]

        assert body["title"] == "Past simple"
        assert body["scheduledStart"] == SCHEDULED_START
        assert body["durationMinutes"] == 60

    # GIVEN a lesson
    # WHEN the tutor sends its start or its duration as null, or a start in the year 1
    # THEN the API answers 400
    @pytest.mark.parametrize(
        "change",
        [
            {"scheduledStart": None},
            {"durationMinutes": None},
            {"scheduledStart": "0001-01-01T00:00:00Z"},
        ],
        ids=["no-start", "no-duration", "start-of-calendar"],
    )
    async def test_rejects_an_invalid_schedule(self, client, lesson, change):
        response = await client.patch(f"/api/v1/lessons/{lesson['id']}", json=change)

        assert response.status_code == 400

    # GIVEN a lesson with a description and a price
    # WHEN the tutor sends an empty description and a price of zero
    # THEN both are stored instead of the earlier values
    async def test_stores_an_empty_description_and_a_zero_price(self, client, lesson):
        path = f"/api/v1/lessons/{lesson['id']}"
        await client.patch(
            path, json={"description": "Bring the workbook", "price": "150.00", "currency": "PLN"}
        )

        response = await client.patch(
            path, json={"description": "", "price": "0.00", "currency": "PLN"}
        )

        assert response.status_code == 200
        body = response.json()["data"]
        assert (body["description"], body["price"], body["currency"]) == ("", "0.00", "PLN")

    # GIVEN a lesson with every optional field filled
    # WHEN the tutor sends all of them as null
    # THEN all of them are cleared
    async def test_clears_the_optional_fields_sent_as_null(self, client, workspace, payload):
        lesson = (
            await client.post(
                "/api/v1/lessons",
                json=payload
                | {
                    "workspaceId": workspace["id"],
                    "title": "Past simple",
                    "description": "Bring the workbook",
                    "meetingUrl": "https://meet.lumen.io/abc",
                    "price": "150.00",
                    "currency": "PLN",
                },
            )
        ).json()["data"]

        response = await client.patch(
            f"/api/v1/lessons/{lesson['id']}",
            json={
                "workspaceId": None,
                "title": None,
                "description": None,
                "meetingUrl": None,
                "price": None,
                "currency": None,
            },
        )

        assert response.status_code == 200
        body = response.json()["data"]
        assert body["workspaceId"] is None
        assert body["title"] is None
        assert body["description"] is None
        assert body["meetingUrl"] is None
        assert body["price"] is None
        assert body["currency"] is None

    # GIVEN a lesson outside a class
    # WHEN the tutor moves it to a class
    # THEN the lesson belongs to this class
    async def test_moves_the_lesson_to_the_workspace(self, client, workspace, payload):
        lesson = (await client.post("/api/v1/lessons", json=payload)).json()["data"]

        body = (
            await client.patch(
                f"/api/v1/lessons/{lesson['id']}", json={"workspaceId": workspace["id"]}
            )
        ).json()["data"]

        assert body["workspaceId"] == workspace["id"]

    # GIVEN an id that belongs to no class
    # WHEN the tutor moves a lesson to it
    # THEN the API answers 404
    async def test_answers_404_for_an_unknown_workspace(self, client, lesson):
        response = await client.patch(
            f"/api/v1/lessons/{lesson['id']}", json={"workspaceId": str(uuid4())}
        )

        assert response.status_code == 404

    # GIVEN a class of the tutor
    # WHEN another tutor moves a lesson to it and to a class that does not exist
    # THEN both answers are the same 404
    async def test_hides_another_tutors_workspace(self, client, workspace, another_tutor, payload):
        lesson = (await client.post("/api/v1/lessons", json=payload)).json()["data"]

        for workspace_id in (workspace["id"], str(uuid4())):
            response = await client.patch(
                f"/api/v1/lessons/{lesson['id']}", json={"workspaceId": workspace_id}
            )

            assert response.status_code == 404
            assert error_body(response) == {
                "status": 404,
                "message": f"Workspace not found: {workspace_id}",
            }

    # GIVEN a lesson of the tutor
    # WHEN the tutor sends the price as null without the currency
    # THEN the API answers 400
    async def test_rejects_clearing_the_price_without_the_currency(self, client, lesson):
        response = await client.patch(f"/api/v1/lessons/{lesson['id']}", json={"price": None})

        assert response.status_code == 400


class TestDeleteLesson:
    # GIVEN a lesson of the tutor
    # WHEN the tutor deletes it
    # THEN the API answers 204, and the lesson is no longer found
    async def test_removes_the_lesson(self, client, lesson):
        response = await client.delete(f"/api/v1/lessons/{lesson['id']}")

        assert response.status_code == 204
        assert (await client.get(f"/api/v1/lessons/{lesson['id']}")).status_code == 404


MEET = "https://meet.google.com/abc-mnop-xyz"
MEET_SCOPE = "openid email profile https://www.googleapis.com/auth/meetings.space.created"
ZOOM = "https://us05web.zoom.us/j/85746065432?pwd=abc"
ZOOM_SCOPE = "user:read:user meeting:write:meeting"
GENERATE_MEET = {"platform": "GOOGLE_MEET"}
GENERATE_ZOOM = {"platform": "ZOOM"}


class FakeMeetingProvider:
    def __init__(self, meeting: Meeting) -> None:
        self.meeting = meeting
        self.tokens: list[str] = []
        self.failure: Exception | None = None

    async def create_meeting(self, access_token) -> Meeting:
        self.tokens.append(access_token)
        if self.failure:
            raise self.failure
        return self.meeting


@pytest.fixture
def meeting_providers(app) -> dict[MeetingPlatform, FakeMeetingProvider]:
    providers = {
        MeetingPlatform.GOOGLE_MEET: FakeMeetingProvider(
            Meeting(meeting_id="spaces/jQCFfuBOdN5z", url=MEET)
        ),
        MeetingPlatform.ZOOM: FakeMeetingProvider(Meeting(meeting_id="85746065432", url=ZOOM)),
    }
    app.dependency_overrides[get_google_meet_provider] = lambda: providers[
        MeetingPlatform.GOOGLE_MEET
    ]
    app.dependency_overrides[get_zoom_meeting_provider] = lambda: providers[MeetingPlatform.ZOOM]
    return providers


@pytest.fixture
def meet(meeting_providers) -> FakeMeetingProvider:
    return meeting_providers[MeetingPlatform.GOOGLE_MEET]


@pytest.fixture
def zoom(meeting_providers) -> FakeMeetingProvider:
    return meeting_providers[MeetingPlatform.ZOOM]


@pytest.fixture
def store_connection(client, signed_in, test_env):
    encryptor = FernetTokenEncryptor(test_env["OAUTH_TOKEN_ENCRYPTION_KEY"])

    async def store(**overrides) -> None:
        user_id = (await client.get("/api/v1/users/me")).json()["data"]["id"]
        defaults = {
            "user_id": user_id,
            "provider": OAuthProvider.GOOGLE,
            "provider_user_id": "108371829371",
            "access_token": "ya29.access",
            "refresh_token": "1//0e-refresh",
            "token_expires_at": utcnow() + timedelta(hours=1),
            "scope": MEET_SCOPE,
        }
        async with AsyncSession(get_engine()) as session:
            await SqlAlchemyOAuthConnectionRepository(session, encryptor).create(
                OAuthConnection(**(defaults | overrides))
            )
            await session.commit()

    return store


@pytest.fixture
async def meet_connected(store_connection) -> None:
    await store_connection()


@pytest.fixture
def store_zoom_connection(store_connection):
    async def store(**overrides) -> None:
        await store_connection(
            **(
                {
                    "provider": OAuthProvider.ZOOM,
                    "provider_user_id": "KDcuGIm1QgePTO8WbOqwIQ",
                    "access_token": "zoom-access",
                    "refresh_token": "zoom-refresh",
                    "scope": ZOOM_SCOPE,
                }
                | overrides
            )
        )

    return store


@pytest.fixture
async def zoom_connected(store_zoom_connection) -> None:
    await store_zoom_connection()


class FakeTokenRefresher:
    def __init__(self, access_token: str, scope: str) -> None:
        self.access_token = access_token
        self.scope = scope

    async def refresh(self, refresh_token) -> ProviderAccessToken:
        return ProviderAccessToken(
            access_token=self.access_token,
            refresh_token=f"{refresh_token}-rotated",
            expires_at=utcnow() + timedelta(hours=1),
            scope=self.scope,
        )


class RevokedTokenRefresher:
    async def refresh(self, refresh_token) -> ProviderAccessToken:
        raise InvalidGrantError("Google answered 400: Token has been expired or revoked.")


def refreshing(app, refresher) -> None:
    app.dependency_overrides[get_token_refreshers] = lambda: {
        OAuthProvider.GOOGLE: refresher,
        OAuthProvider.ZOOM: refresher,
    }


class FakeTokenRevoker:
    async def revoke_token(self, token) -> None:
        return None


async def stored_tokens(test_env, provider: OAuthProvider) -> tuple[str | None, str | None]:
    encryptor = FernetTokenEncryptor(test_env["OAUTH_TOKEN_ENCRYPTION_KEY"])
    async with get_engine().begin() as connection:
        access, refresh = (
            await connection.execute(
                sa.text(
                    "SELECT access_token_encrypted, refresh_token_encrypted "
                    "FROM oauth_connection WHERE provider = :provider"
                ),
                {"provider": provider.value},
            )
        ).one()
    return encryptor.decrypt(access), encryptor.decrypt(refresh)


async def stored_meeting(lesson_id: str) -> tuple[str | None, str | None]:
    async with get_engine().begin() as connection:
        platform, meeting_id = (
            await connection.execute(
                sa.text("SELECT meeting_platform, meeting_id FROM lesson WHERE id = :id"),
                {"id": UUID(lesson_id)},
            )
        ).one()
    return platform, meeting_id


async def lesson_count() -> int:
    async with get_engine().begin() as connection:
        return (await connection.execute(sa.text("SELECT count(*) FROM lesson"))).scalar_one()


class TestCreateLessonWithAGeneratedMeeting:
    # GIVEN a tutor with Google Meet connected
    # WHEN the tutor creates a lesson without a link
    # THEN the lesson has no link, and Google is not called
    async def test_never_asks_google_for_a_link(self, client, meet_connected, meet, payload):
        response = await client.post("/api/v1/lessons", json=payload)

        assert response.status_code == 201
        assert response.json()["data"]["meetingUrl"] is None
        assert meet.tokens == []

    # GIVEN a signed-in tutor
    # WHEN the tutor creates a lesson with a blank link
    # THEN the lesson has no link
    async def test_saves_a_blank_link_as_none(self, client, signed_in, payload):
        response = await client.post("/api/v1/lessons", json=payload | {"meetingUrl": "   "})

        assert response.json()["data"]["meetingUrl"] is None

    # GIVEN a Google Meet link generated for the form
    # WHEN the tutor creates a lesson with it
    # THEN the lesson has the link, and the Meet space is stored
    async def test_remembers_the_space_of_a_meet_link_generated_in_the_form(
        self, client, meet_connected, meet, payload
    ):
        meeting = (await client.post("/api/v1/lessons/meetings", json=GENERATE_MEET)).json()["data"]

        body = (await client.post("/api/v1/lessons", json=payload | meeting)).json()["data"]

        assert body["meetingUrl"] == MEET
        assert await stored_meeting(body["id"]) == ("GOOGLE_MEET", "spaces/jQCFfuBOdN5z")

    # GIVEN a Zoom link generated for the form
    # WHEN the tutor creates a lesson with it
    # THEN the lesson has the link, and the id of the Zoom meeting is stored
    async def test_remembers_the_id_of_a_zoom_link_generated_in_the_form(
        self, client, zoom_connected, zoom, payload
    ):
        meeting = (await client.post("/api/v1/lessons/meetings", json=GENERATE_ZOOM)).json()["data"]

        body = (await client.post("/api/v1/lessons", json=payload | meeting)).json()["data"]

        assert body["meetingUrl"] == ZOOM
        assert await stored_meeting(body["id"]) == ("ZOOM", "85746065432")

    # GIVEN a lesson with a generated meeting
    # WHEN the API returns it
    # THEN the answer has neither the platform nor the id of the meeting
    async def test_keeps_the_meeting_out_of_the_response(self, client, signed_in, payload):
        body = (
            await client.post(
                "/api/v1/lessons",
                json=payload
                | {"meetingUrl": ZOOM, "meetingPlatform": "ZOOM", "meetingId": "85746065432"},
            )
        ).json()["data"]

        assert "meetingPlatform" not in body
        assert "meetingId" not in body

    # GIVEN a link typed by hand
    # WHEN the tutor creates a lesson with it
    # THEN the lesson has the link, and no meeting is stored
    async def test_keeps_a_typed_link_without_a_meeting(self, client, signed_in, payload):
        body = (
            await client.post(
                "/api/v1/lessons", json=payload | {"meetingUrl": "https://zoom.us/j/1"}
            )
        ).json()["data"]

        assert body["meetingUrl"] == "https://zoom.us/j/1"
        assert await stored_meeting(body["id"]) == (None, None)

    # GIVEN a meeting with a missing part, a wrong id or an unknown platform
    # WHEN the tutor creates a lesson with it
    # THEN the API answers 400
    @pytest.mark.parametrize(
        "meeting",
        [
            {"meetingPlatform": "GOOGLE_MEET", "meetingId": "jQCFfuBOdN5z"},
            {"meetingPlatform": "ZOOM", "meetingId": "spaces/jQCFfuBOdN5z"},
            {"meetingPlatform": "ZOOM"},
            {"meetingId": "85746065432"},
            {"meetingPlatform": "TEAMS", "meetingId": "85746065432"},
        ],
        ids=["malformed-space", "space-as-zoom", "no-id", "no-platform", "unknown-platform"],
    )
    async def test_rejects_an_incomplete_or_malformed_meeting(
        self, client, signed_in, payload, meeting
    ):
        response = await client.post(
            "/api/v1/lessons", json=payload | {"meetingUrl": MEET} | meeting
        )

        assert response.status_code == 400


class TestUpdateLessonWithAGeneratedMeeting:
    # GIVEN a Google Meet link generated for the form
    # WHEN the tutor updates a lesson with it
    # THEN the lesson has the link, and the Meet space is stored
    async def test_remembers_the_space_of_a_meet_link_generated_in_the_form(
        self, client, meet_connected, meet, lesson
    ):
        meeting = (await client.post("/api/v1/lessons/meetings", json=GENERATE_MEET)).json()["data"]

        body = (await client.patch(f"/api/v1/lessons/{lesson['id']}", json=meeting)).json()["data"]

        assert body["meetingUrl"] == MEET
        assert await stored_meeting(body["id"]) == ("GOOGLE_MEET", "spaces/jQCFfuBOdN5z")

    # GIVEN a Zoom link generated for the form
    # WHEN the tutor updates a lesson with it
    # THEN the lesson has the link, and the id of the Zoom meeting is stored
    async def test_remembers_the_id_of_a_zoom_link_generated_in_the_form(
        self, client, zoom_connected, zoom, lesson
    ):
        meeting = (await client.post("/api/v1/lessons/meetings", json=GENERATE_ZOOM)).json()["data"]

        body = (await client.patch(f"/api/v1/lessons/{lesson['id']}", json=meeting)).json()["data"]

        assert body["meetingUrl"] == ZOOM
        assert await stored_meeting(body["id"]) == ("ZOOM", "85746065432")

    # GIVEN a lesson with a generated Zoom meeting
    # WHEN the tutor replaces its link with another one
    # THEN the stored platform and id are cleared
    async def test_forgets_the_meeting_once_a_typed_link_replaces_it(
        self, client, zoom_connected, zoom, lesson
    ):
        meeting = (await client.post("/api/v1/lessons/meetings", json=GENERATE_ZOOM)).json()["data"]
        await client.patch(f"/api/v1/lessons/{lesson['id']}", json=meeting)

        await client.patch(f"/api/v1/lessons/{lesson['id']}", json={"meetingUrl": MEET})

        assert await stored_meeting(lesson["id"]) == (None, None)

    # GIVEN a lesson of the tutor
    # WHEN the tutor sends a link and a platform without the id of the meeting
    # THEN the API answers 400
    async def test_rejects_a_platform_without_an_id(self, client, lesson):
        response = await client.patch(
            f"/api/v1/lessons/{lesson['id']}", json={"meetingUrl": ZOOM, "meetingPlatform": "ZOOM"}
        )

        assert response.status_code == 400


class TestCreateMeeting:
    # GIVEN a tutor with Google Meet connected
    # WHEN the tutor asks for a Meet link
    # THEN the API returns the link, the platform and the id of the space
    async def test_returns_a_fresh_meet_link(self, client, meet_connected, meet):
        response = await client.post("/api/v1/lessons/meetings", json=GENERATE_MEET)

        assert response.status_code == 200
        assert response.json()["data"] == {
            "meetingUrl": MEET,
            "meetingPlatform": "GOOGLE_MEET",
            "meetingId": "spaces/jQCFfuBOdN5z",
        }

    # GIVEN a tutor with a stored Google token
    # WHEN the tutor asks for a Meet link
    # THEN the space is created with this token
    async def test_creates_the_meeting_with_the_tutors_stored_token(
        self, client, meet_connected, meet
    ):
        await client.post("/api/v1/lessons/meetings", json=GENERATE_MEET)

        assert meet.tokens == ["ya29.access"]

    # GIVEN a tutor without lessons
    # WHEN the tutor asks for a Meet link
    # THEN no lesson is created
    async def test_touches_no_lesson(self, client, meet_connected, meet):
        await client.post("/api/v1/lessons/meetings", json=GENERATE_MEET)

        assert await lesson_count() == 0

    # GIVEN a Google token that has expired
    # WHEN the tutor asks for a Meet link
    # THEN the token is refreshed, used and stored
    async def test_saves_a_refreshed_token(self, app, client, store_connection, meet, test_env):
        await store_connection(token_expires_at=utcnow() - timedelta(minutes=5))
        refreshing(app, FakeTokenRefresher("ya29.refreshed", MEET_SCOPE))

        response = await client.post("/api/v1/lessons/meetings", json=GENERATE_MEET)

        assert response.status_code == 200
        assert meet.tokens == ["ya29.refreshed"]
        assert (await stored_tokens(test_env, OAuthProvider.GOOGLE))[0] == "ya29.refreshed"

    # GIVEN a tutor without Google Meet connected
    # WHEN the tutor asks for a Meet link
    # THEN the API answers 409, and Google is not called
    async def test_refuses_a_tutor_without_meet_access(self, client, signed_in, meet):
        response = await client.post("/api/v1/lessons/meetings", json=GENERATE_MEET)

        assert response.status_code == 409
        assert response.json()["message"] == "Google Meet is not connected"
        assert meet.tokens == []

    # GIVEN a tutor who turned Google Meet off
    # WHEN the tutor asks for a Meet link
    # THEN the API answers 409, and Google is not called
    async def test_refuses_after_the_tutor_turned_meet_off(self, app, client, meet_connected, meet):
        app.dependency_overrides[get_token_revokers] = lambda: {
            OAuthProvider.GOOGLE: FakeTokenRevoker()
        }
        await client.delete("/api/v1/integrations/GOOGLE/permissions/MEET")

        response = await client.post("/api/v1/lessons/meetings", json=GENERATE_MEET)

        assert response.status_code == 409
        assert meet.tokens == []

    # GIVEN an expired token whose access was taken back in Google
    # WHEN the tutor asks for a Meet link
    # THEN the API answers 409, and the permissions are shown as turned off
    async def test_forgets_a_grant_google_revoked(self, app, client, store_connection, meet):
        await store_connection(token_expires_at=utcnow() - timedelta(minutes=5))
        refreshing(app, RevokedTokenRefresher())

        response = await client.post("/api/v1/lessons/meetings", json=GENERATE_MEET)

        assert response.status_code == 409
        integrations = (await client.get("/api/v1/integrations")).json()["data"]
        assert integrations[0]["permissions"] == [
            {"permission": "MEET", "enabled": False},
            {"permission": "CALENDAR", "enabled": False},
        ]

    # GIVEN a tutor with Google Meet connected
    # WHEN another tutor asks for a Meet link
    # THEN the API answers 409, and Google is not called
    async def test_never_borrows_another_tutors_google_account(self, client, meet_connected, meet):
        eve = {"email": "eve@lumen.io", "password": "s3cret-password"}
        await client.post("/api/v1/auth/register", json=eve | {"fullName": "Eve", "role": "TUTOR"})
        await client.post("/api/v1/auth/login", json=eve)

        response = await client.post("/api/v1/lessons/meetings", json=GENERATE_MEET)

        assert response.status_code == 409
        assert meet.tokens == []

    # GIVEN Google that is unavailable
    # WHEN the tutor asks for a Meet link
    # THEN the API answers 502 without the details of Google
    async def test_answers_502_when_google_fails(self, client, meet_connected, meet):
        meet.failure = ExternalServiceError(
            "Google answered 503 on POST https://meet.googleapis.com/v2/spaces: Backend Error"
        )

        response = await client.post("/api/v1/lessons/meetings", json=GENERATE_MEET)

        assert response.status_code == 502
        assert response.json()["message"] == "Google Meet could not create a link"
        assert "googleapis" not in response.text

    # GIVEN a tutor with Google Meet connected
    # WHEN the tutor asks for a link without a platform or with an unknown one
    # THEN the API answers 400, and Google is not called
    @pytest.mark.parametrize("body", [None, {}, {"platform": "TEAMS"}])
    async def test_rejects_a_missing_or_unknown_platform(self, client, meet_connected, meet, body):
        response = await client.post("/api/v1/lessons/meetings", json=body)

        assert response.status_code == 400
        assert meet.tokens == []

    # GIVEN a signed-in student
    # WHEN the student asks for a Meet link
    # THEN the API answers 403
    async def test_rejects_a_student(self, client, meet):
        sam = {"email": "sam@lumen.io", "password": "s3cret-password"}
        await client.post(
            "/api/v1/auth/register", json=sam | {"fullName": "Sam", "role": "STUDENT"}
        )
        await client.post("/api/v1/auth/login", json=sam)

        assert (
            await client.post("/api/v1/lessons/meetings", json=GENERATE_MEET)
        ).status_code == 403

    # GIVEN a tutor who has already asked for 20 links
    # WHEN the tutor asks for one more
    # THEN the API answers 429
    async def test_limits_how_often_a_tutor_asks(self, client, meet_connected, meet):
        for _ in range(20):
            response = await client.post("/api/v1/lessons/meetings", json=GENERATE_MEET)
            assert response.status_code == 200

        assert (
            await client.post("/api/v1/lessons/meetings", json=GENERATE_MEET)
        ).status_code == 429


class TestCreateZoomMeeting:
    # GIVEN a tutor with Zoom connected
    # WHEN the tutor asks for a Zoom link
    # THEN the API returns the link, the platform and the id of the meeting
    async def test_returns_a_fresh_zoom_link(self, client, zoom_connected, zoom):
        response = await client.post("/api/v1/lessons/meetings", json=GENERATE_ZOOM)

        assert response.status_code == 200
        assert response.json()["data"] == {
            "meetingUrl": ZOOM,
            "meetingPlatform": "ZOOM",
            "meetingId": "85746065432",
        }

    # GIVEN a tutor with Google and Zoom connected
    # WHEN the tutor asks for a Zoom link
    # THEN the meeting is created with the Zoom token, and Google is not called
    async def test_creates_the_meeting_with_the_tutors_zoom_token(
        self, client, meet_connected, zoom_connected, meet, zoom
    ):
        await client.post("/api/v1/lessons/meetings", json=GENERATE_ZOOM)

        assert zoom.tokens == ["zoom-access"]
        assert meet.tokens == []

    # GIVEN a tutor with only Google connected
    # WHEN the tutor asks for a Zoom link
    # THEN the API answers 409 and names Zoom
    async def test_refuses_a_tutor_with_only_google_connected(self, client, meet_connected, zoom):
        response = await client.post("/api/v1/lessons/meetings", json=GENERATE_ZOOM)

        assert response.status_code == 409
        assert response.json()["message"] == "Zoom is not connected"
        assert zoom.tokens == []

    # GIVEN a Zoom token that has expired
    # WHEN the tutor asks for a Zoom link
    # THEN the new access token is used, and both new tokens are stored
    async def test_saves_the_rotated_zoom_tokens(
        self, app, client, store_zoom_connection, zoom, test_env
    ):
        await store_zoom_connection(token_expires_at=utcnow() - timedelta(minutes=5))
        refreshing(app, FakeTokenRefresher("zoom-refreshed", ZOOM_SCOPE))

        response = await client.post("/api/v1/lessons/meetings", json=GENERATE_ZOOM)

        assert response.status_code == 200
        assert zoom.tokens == ["zoom-refreshed"]
        assert await stored_tokens(test_env, OAuthProvider.ZOOM) == (
            "zoom-refreshed",
            "zoom-refresh-rotated",
        )

    # GIVEN Zoom that is unavailable
    # WHEN the tutor asks for a Zoom link
    # THEN the API answers 502 without the details of Zoom
    async def test_answers_502_when_zoom_fails(self, client, zoom_connected, zoom):
        zoom.failure = ExternalServiceError(
            "Zoom answered 429 on POST https://api.zoom.us/v2/users/me/meetings: Too many"
        )

        response = await client.post("/api/v1/lessons/meetings", json=GENERATE_ZOOM)

        assert response.status_code == 502
        assert response.json()["message"] == "Zoom could not create a link"
        assert "api.zoom.us" not in response.text


def starting_in(offset: timedelta) -> str:
    return (utcnow() + offset).isoformat()


@pytest.fixture
async def another_tutor(client) -> None:
    eve = {"email": "eve@lumen.io", "password": "s3cret-password"}
    await client.post("/api/v1/auth/register", json=eve | {"fullName": "Eve", "role": "TUTOR"})
    await client.post("/api/v1/auth/login", json=eve)


# GIVEN a lesson of the tutor
# WHEN another tutor requests one of the lesson routes for it and for a lesson that does not exist
# THEN both answers are the same 404
@pytest.mark.parametrize(
    ("method", "suffix", "body"),
    [
        ("GET", "", None),
        ("PATCH", "", {"title": "Taken"}),
        ("DELETE", "", None),
        ("PATCH", "/status", {"status": "COMPLETED"}),
        ("GET", "/attendance", None),
        ("PUT", f"/attendance/{uuid4()}", ABSENT_MARK),
        ("DELETE", f"/attendance/{uuid4()}", None),
    ],
    ids=[
        "get",
        "update",
        "delete",
        "status",
        "attendance",
        "set-attendance",
        "reset-attendance",
    ],
)
async def test_hides_another_tutors_lesson(client, lesson, another_tutor, method, suffix, body):
    for lesson_id in (lesson["id"], str(uuid4())):
        response = await client.request(method, f"/api/v1/lessons/{lesson_id}{suffix}", json=body)

        assert response.status_code == 404
        assert error_body(response) == {"status": 404, "message": f"Lesson not found: {lesson_id}"}


@pytest.fixture
async def upcoming_lesson(client, signed_in, payload) -> dict:
    response = await client.post(
        "/api/v1/lessons", json=payload | {"scheduledStart": starting_in(timedelta(days=1))}
    )
    return response.json()["data"]


@pytest.fixture
async def finished_lesson(client, signed_in, payload) -> dict:
    response = await client.post(
        "/api/v1/lessons", json=payload | {"scheduledStart": starting_in(-timedelta(hours=2))}
    )
    return response.json()["data"]


@pytest.fixture
async def rostered_student(client, signed_in, add_to_roster) -> str:
    student = {"email": "john@lumen.io", "password": "s3cret-password"}
    await client.post(
        "/api/v1/auth/register", json=student | {"fullName": "John Doe", "role": "STUDENT"}
    )
    return await add_to_roster(student)


@pytest.fixture
async def group_lesson(client, workspace, rostered_student, payload) -> dict:
    await client.post(
        f"/api/v1/workspaces/{workspace['id']}/students", json={"tutorStudentId": rostered_student}
    )
    response = await client.post("/api/v1/lessons", json=payload | {"workspaceId": workspace["id"]})
    return response.json()["data"]


class TestReportedStatus:
    # GIVEN a lesson that starts tomorrow
    # WHEN the API returns it
    # THEN it is scheduled and not chargeable
    async def test_reports_an_upcoming_lesson_as_scheduled(self, upcoming_lesson):
        assert upcoming_lesson["status"] == "SCHEDULED"
        assert upcoming_lesson["chargeable"] is False

    # GIVEN a lesson that ended an hour ago
    # WHEN the API returns it
    # THEN it is completed and chargeable
    async def test_reports_a_finished_lesson_as_completed_and_chargeable(self, finished_lesson):
        assert finished_lesson["status"] == "COMPLETED"
        assert finished_lesson["chargeable"] is True


class TestChangeLessonStatus:
    async def change(self, client, lesson, **body):
        return await client.patch(f"/api/v1/lessons/{lesson['id']}/status", json=body)

    # GIVEN an upcoming lesson
    # WHEN the tutor cancels it with a charge
    # THEN it is cancelled and chargeable
    async def test_cancels_with_a_charge(self, client, upcoming_lesson):
        response = await self.change(client, upcoming_lesson, status="CANCELLED", chargeable=True)

        assert response.status_code == 200
        assert response.json()["data"]["status"] == "CANCELLED"
        assert response.json()["data"]["chargeable"] is True

    # GIVEN an upcoming lesson
    # WHEN the tutor cancels it without a charge
    # THEN it is cancelled and not chargeable
    async def test_cancels_free_of_charge(self, client, upcoming_lesson):
        body = (
            await self.change(client, upcoming_lesson, status="CANCELLED", chargeable=False)
        ).json()["data"]

        assert body["status"] == "CANCELLED"
        assert body["chargeable"] is False

    # GIVEN an upcoming lesson
    # WHEN the tutor marks it as completed
    # THEN it is completed and chargeable
    async def test_completes_a_lesson_ahead_of_time(self, client, upcoming_lesson):
        body = (await self.change(client, upcoming_lesson, status="COMPLETED")).json()["data"]

        assert body["status"] == "COMPLETED"
        assert body["chargeable"] is True

    # GIVEN a lesson cancelled with a charge
    # WHEN the tutor schedules it again
    # THEN it is scheduled and not chargeable
    async def test_reverts_a_cancellation(self, client, upcoming_lesson):
        await self.change(client, upcoming_lesson, status="CANCELLED", chargeable=True)

        body = (await self.change(client, upcoming_lesson, status="SCHEDULED")).json()["data"]

        assert body["status"] == "SCHEDULED"
        assert body["chargeable"] is False

    # GIVEN a cancelled lesson
    # WHEN the tutor opens it again
    # THEN it is still cancelled
    async def test_keeps_the_outcome(self, client, upcoming_lesson):
        await self.change(client, upcoming_lesson, status="CANCELLED", chargeable=False)

        body = (await client.get(f"/api/v1/lessons/{upcoming_lesson['id']}")).json()["data"]

        assert body["status"] == "CANCELLED"

    # GIVEN an upcoming lesson
    # WHEN the tutor cancels it without saying anything about the charge
    # THEN the API answers 400
    async def test_requires_the_charge_to_cancel(self, client, upcoming_lesson):
        response = await self.change(client, upcoming_lesson, status="CANCELLED")

        assert response.status_code == 400


class TestStatusFilter:
    @pytest.fixture
    async def lessons(self, client, signed_in, payload) -> dict[str, str]:
        async def create(offset: timedelta) -> str:
            response = await client.post(
                "/api/v1/lessons", json=payload | {"scheduledStart": starting_in(offset)}
            )
            return response.json()["data"]["id"]

        finished = await create(-timedelta(days=1))
        upcoming = await create(timedelta(days=1))
        cancelled = await create(timedelta(days=2))
        await client.patch(
            f"/api/v1/lessons/{cancelled}/status", json={"status": "CANCELLED", "chargeable": False}
        )
        return {"COMPLETED": finished, "SCHEDULED": upcoming, "CANCELLED": cancelled}

    # GIVEN a finished, an upcoming and a cancelled lesson
    # WHEN the tutor filters the lessons by one of the statuses
    # THEN only the lesson with this status is returned
    @pytest.mark.parametrize("status", ["COMPLETED", "SCHEDULED", "CANCELLED"])
    async def test_filters_by_the_reported_status(self, client, lessons, status):
        body = (
            await client.get(
                "/api/v1/lessons",
                params={
                    "from": starting_in(-timedelta(days=3)),
                    "to": starting_in(timedelta(days=3)),
                    "status": status,
                },
            )
        ).json()["data"]

        assert [lesson["id"] for lesson in body] == [lessons[status]]


async def store_memberships(workspace, tutor_student_id: str, start: datetime, periods) -> None:
    async with get_engine().begin() as connection:
        await connection.execute(
            sa.text(
                "INSERT INTO workspace_student "
                "(id, workspace_id, tutor_student_id, added_at, removed_at) "
                "VALUES (:id, :workspace_id, :tutor_student_id, :added_at, :removed_at)"
            ),
            [
                {
                    "id": uuid4(),
                    "workspace_id": workspace["id"],
                    "tutor_student_id": tutor_student_id,
                    "added_at": start + timedelta(hours=added),
                    "removed_at": None if removed is None else start + timedelta(hours=removed),
                }
                for added, removed in periods
            ],
        )


class TestLessonAttendance:
    def url(self, lesson, tutor_student_id: str = "") -> str:
        base = f"/api/v1/lessons/{lesson['id']}/attendance"
        return f"{base}/{tutor_student_id}" if tutor_student_id else base

    # GIVEN a lesson of a class without attendance marks
    # WHEN the tutor opens the attendance
    # THEN the member is shown as attended and charged
    async def test_lists_the_members_as_attended(self, client, group_lesson, rostered_student):
        response = await client.get(self.url(group_lesson))

        assert response.status_code == 200
        [participant] = response.json()["data"]
        assert participant["tutorStudentId"] == rostered_student
        assert participant["fullName"] == "John Doe"
        assert participant["status"] == "ATTENDED"
        assert participant["chargeable"] is True
        assert participant["notified"] is False

    # GIVEN a lesson of a class
    # WHEN the tutor marks a member absent
    # THEN the attendance shows the absence with its flags
    async def test_marks_a_member_absent(self, client, group_lesson, rostered_student):
        response = await client.put(self.url(group_lesson, rostered_student), json=ABSENT_MARK)

        assert response.status_code == 200
        assert response.json()["data"]["status"] == "ABSENT"
        [participant] = (await client.get(self.url(group_lesson))).json()["data"]
        assert participant["status"] == "ABSENT"
        assert participant["chargeable"] is False
        assert participant["notified"] is True

    # GIVEN a member marked absent without a charge
    # WHEN the tutor marks the same member again with other flags
    # THEN the attendance shows the new flags
    async def test_changes_an_existing_mark(self, client, group_lesson, rostered_student):
        await client.put(self.url(group_lesson, rostered_student), json=ABSENT_MARK)

        await client.put(
            self.url(group_lesson, rostered_student),
            json=ABSENT_MARK | {"chargeable": True, "notified": False},
        )

        [participant] = (await client.get(self.url(group_lesson))).json()["data"]
        assert participant["chargeable"] is True
        assert participant["notified"] is False

    # GIVEN a member marked absent
    # WHEN the tutor resets the mark
    # THEN the member is shown as attended
    async def test_resets_a_member_to_attended(self, client, group_lesson, rostered_student):
        await client.put(self.url(group_lesson, rostered_student), json=ABSENT_MARK)

        response = await client.delete(self.url(group_lesson, rostered_student))

        assert response.status_code == 204
        [participant] = (await client.get(self.url(group_lesson))).json()["data"]
        assert participant["status"] == "ATTENDED"

    # GIVEN a student who is not in the class of the lesson
    # WHEN the tutor marks the student absent
    # THEN the API answers 404
    async def test_answers_404_for_a_student_outside_the_workspace(self, client, group_lesson):
        response = await client.put(self.url(group_lesson, str(uuid4())), json=ABSENT_MARK)

        assert response.status_code == 404

    # GIVEN a student who joined or left the class around the start of a past lesson
    # WHEN the tutor opens the attendance and marks the student absent
    # THEN both work only for a student who was in the class when the lesson started
    @pytest.mark.parametrize(
        ("periods", "took_part"),
        [
            ([(-24, None)], True),
            ([(-24, 1)], True),
            ([(-24, 0)], False),
            ([(1, None)], False),
            ([(-24, 1), (2, None)], True),
            ([(-24, -2), (2, None)], False),
        ],
        ids=[
            "still-a-member",
            "removed-after",
            "removed-at-the-start",
            "added-after",
            "added-again",
            "away-at-the-time",
        ],
    )
    async def test_goes_by_the_members_at_the_start_of_the_lesson(
        self, client, workspace, rostered_student, payload, periods, took_part
    ):
        start = utcnow() - timedelta(days=3)
        await store_memberships(workspace, rostered_student, start, periods)
        lesson = (
            await client.post(
                "/api/v1/lessons",
                json=payload
                | {"workspaceId": workspace["id"], "scheduledStart": start.isoformat()},
            )
        ).json()["data"]

        listed = (await client.get(self.url(lesson))).json()["data"]
        marked = await client.put(self.url(lesson, rostered_student), json=ABSENT_MARK)

        assert [item["tutorStudentId"] for item in listed] == [rostered_student] * took_part
        assert marked.status_code == (200 if took_part else 404)

    # GIVEN a lesson of a class
    # WHEN the tutor marks a member with the status "attended"
    # THEN the API answers 400
    async def test_rejects_an_attended_mark(self, client, group_lesson, rostered_student):
        response = await client.put(
            self.url(group_lesson, rostered_student), json=ABSENT_MARK | {"status": "ATTENDED"}
        )

        assert response.status_code == 400

    # GIVEN a lesson outside a class
    # WHEN the tutor opens the attendance
    # THEN the list is empty
    async def test_answers_no_one_for_a_standalone_lesson(self, client, lesson):
        assert (await client.get(self.url(lesson))).json()["data"] == []

    # GIVEN a lesson of a class of the tutor
    # WHEN another tutor opens the attendance
    # THEN the API answers 404
    async def test_hides_another_tutors_lesson(self, client, group_lesson, another_tutor):
        assert (await client.get(self.url(group_lesson))).status_code == 404

    # GIVEN a student in the roster of the tutor
    # WHEN another tutor marks this student and an unknown one absent in an own lesson
    # THEN both answers are the same 404
    async def test_hides_another_tutors_student(
        self, client, rostered_student, another_tutor, payload
    ):
        workspace = (await client.post("/api/v1/workspaces", json={"name": "Physics"})).json()[
            "data"
        ]
        lesson = (
            await client.post("/api/v1/lessons", json=payload | {"workspaceId": workspace["id"]})
        ).json()["data"]

        for tutor_student_id in (rostered_student, str(uuid4())):
            response = await client.put(self.url(lesson, tutor_student_id), json=ABSENT_MARK)

            assert response.status_code == 404
            assert error_body(response) == {
                "status": 404,
                "message": f"Lesson participant not found: {tutor_student_id}",
            }

    # GIVEN a student marked absent in a lesson of the tutor
    # WHEN another tutor resets this student and an unknown one in an own lesson
    # THEN the API answers 204 both times, and the mark of the first tutor stays
    async def test_resetting_another_tutors_student_changes_nothing(
        self,
        client,
        group_lesson,
        rostered_student,
        payload,
        signed_in,
        another_tutor,
        sign_in_elsewhere,
    ):
        owner = await sign_in_elsewhere(signed_in)
        await client.put(self.url(group_lesson, rostered_student), json=ABSENT_MARK, headers=owner)
        lesson = (await client.post("/api/v1/lessons", json=payload)).json()["data"]

        for tutor_student_id in (rostered_student, str(uuid4())):
            response = await client.delete(self.url(lesson, tutor_student_id))

            assert response.status_code == 204

        [participant] = (await client.get(self.url(group_lesson), headers=owner)).json()["data"]
        assert participant["status"] == "ABSENT"


async def sync_calendar_of_every_user() -> None:
    async with get_engine().begin() as connection:
        await connection.execute(
            sa.text(
                "INSERT INTO calendar_sync (tutor_id, calendar_id) "
                "SELECT id, 'lumen@group.calendar.google.com' FROM \"user\""
            )
        )


async def queued_calendar_changes() -> list[UUID]:
    async with get_engine().begin() as connection:
        return list(
            (
                await connection.execute(
                    sa.text("SELECT aggregate_id FROM outbox WHERE type = 'SyncLessonCalendar'")
                )
            ).scalars()
        )


class TestCalendarQueue:
    # GIVEN a tutor without a calendar
    # WHEN the tutor creates a lesson
    # THEN nothing is queued for the calendar
    async def test_leaves_the_queue_empty_without_a_synced_calendar(
        self, client, signed_in, payload
    ):
        await client.post("/api/v1/lessons", json=payload)

        assert await queued_calendar_changes() == []

    # GIVEN a tutor with an active calendar
    # WHEN the tutor creates a lesson
    # THEN the lesson is queued for the calendar
    async def test_queues_a_created_lesson(self, client, signed_in, payload):
        await sync_calendar_of_every_user()

        created = (await client.post("/api/v1/lessons", json=payload)).json()["data"]

        assert await queued_calendar_changes() == [UUID(created["id"])]

    # GIVEN a tutor with an active calendar and a lesson
    # WHEN the tutor updates the lesson
    # THEN the lesson is queued for the calendar
    async def test_queues_an_updated_lesson(self, client, lesson):
        await sync_calendar_of_every_user()

        await client.patch(f"/api/v1/lessons/{lesson['id']}", json={"title": "Past simple"})

        assert await queued_calendar_changes() == [UUID(lesson["id"])]

    # GIVEN a tutor with an active calendar and a lesson
    # WHEN the tutor cancels the lesson
    # THEN the lesson is queued for the calendar
    async def test_queues_a_cancelled_lesson(self, client, lesson):
        await sync_calendar_of_every_user()

        await client.patch(
            f"/api/v1/lessons/{lesson['id']}/status",
            json={"status": "CANCELLED", "chargeable": False},
        )

        assert await queued_calendar_changes() == [UUID(lesson["id"])]

    # GIVEN a tutor with an active calendar and a lesson
    # WHEN the tutor deletes the lesson
    # THEN the lesson is queued for the calendar
    async def test_queues_a_deleted_lesson(self, client, lesson):
        await sync_calendar_of_every_user()

        await client.delete(f"/api/v1/lessons/{lesson['id']}")

        assert await queued_calendar_changes() == [UUID(lesson["id"])]


@pytest.fixture
def series_payload() -> dict:
    return {
        "weekdays": ["TU", "TH"],
        "intervalWeeks": 1,
        "startTime": "17:00",
        "firstDate": "2099-09-01",
        "lessonCount": 3,
        "durationMinutes": 60,
    }


@pytest.fixture
async def series(client, signed_in, series_payload) -> dict:
    return (await client.post("/api/v1/lessons/series", json=series_payload)).json()["data"]


async def lessons_from_september(client) -> list[dict]:
    response = await client.get(
        "/api/v1/lessons", params={"from": "2099-09-01T00:00:00Z", "to": "2099-11-01T00:00:00Z"}
    )
    return response.json()["data"]


async def all_series(client) -> list[dict]:
    return (await client.get("/api/v1/lessons/series")).json()["data"]


class TestCreateLessonSeries:
    # GIVEN a signed-in tutor
    # WHEN the tutor creates a series of three lessons on Tuesdays and Thursdays
    # THEN the calendar has these three lessons, and each of them names the series
    async def test_creates_the_lessons_of_the_series(self, client, signed_in, series_payload):
        response = await client.post("/api/v1/lessons/series", json=series_payload)

        assert response.status_code == 201
        series_id = response.json()["data"]["id"]
        lessons = await lessons_from_september(client)
        assert [
            (lesson["scheduledStart"], lesson["seriesId"], lesson["isSeriesException"])
            for lesson in lessons
        ] == [
            ("2099-09-01T15:00:00Z", series_id, False),
            ("2099-09-03T15:00:00Z", series_id, False),
            ("2099-09-08T15:00:00Z", series_id, False),
        ]

    # GIVEN a class of the tutor
    # WHEN the tutor creates a series in it with all optional fields and a number of lessons
    # THEN the API returns the fields, the rule with the date of the last lesson, and the counts
    async def test_answers_the_series(self, client, workspace, series_payload):
        response = await client.post(
            "/api/v1/lessons/series",
            json=series_payload
            | {
                "workspaceId": workspace["id"],
                "title": "Past simple",
                "description": "Bring the workbook",
                "meetingUrl": MEET,
                "price": "150.00",
                "currency": "PLN",
            },
        )

        body = response.json()["data"]
        assert UUID(body.pop("id"))
        assert body.pop("createdAt").endswith("Z")
        assert body.pop("updatedAt").endswith("Z")
        assert body == {
            "workspaceId": workspace["id"],
            "title": "Past simple",
            "description": "Bring the workbook",
            "meetingUrl": MEET,
            "durationMinutes": 60,
            "price": "150.00",
            "currency": "PLN",
            "weekdays": ["TU", "TH"],
            "intervalWeeks": 1,
            "startTime": "17:00:00",
            "timezone": "Europe/Warsaw",
            "firstDate": "2099-09-01",
            "endDate": "2099-09-08",
            "nextLessonStart": "2099-09-01T15:00:00Z",
            "startedLessons": 0,
            "remainingLessons": 3,
        }

    # GIVEN a tutor in Warsaw, where the clocks go back on 25 October 2099
    # WHEN the tutor creates a series at 17:00 every second week around this date
    # THEN every lesson is at 17:00 in Warsaw, which is one hour later in UTC after the change
    async def test_keeps_the_local_time_when_the_clocks_change(
        self, client, signed_in, series_payload
    ):
        change = {
            "weekdays": ["TU"],
            "intervalWeeks": 2,
            "firstDate": "2099-09-29",
            "endDate": "2099-10-31",
            "lessonCount": None,
        }

        await client.post("/api/v1/lessons/series", json=series_payload | change)

        assert [lesson["scheduledStart"] for lesson in await lessons_from_september(client)] == [
            "2099-09-29T15:00:00Z",
            "2099-10-13T15:00:00Z",
            "2099-10-27T16:00:00Z",
        ]

    # GIVEN a class with a price
    # WHEN the tutor creates a series in it without a price
    # THEN the series and its lessons have the price of the class
    async def test_inherits_the_workspace_price(self, client, signed_in, series_payload):
        workspace = (
            await client.post(
                "/api/v1/workspaces",
                json={"name": "Math", "lessonPrice": "90.00", "currency": "PLN"},
            )
        ).json()["data"]

        series = (
            await client.post(
                "/api/v1/lessons/series", json=series_payload | {"workspaceId": workspace["id"]}
            )
        ).json()["data"]

        [summary, *_] = await lessons_from_september(client)
        lesson = (await client.get(f"/api/v1/lessons/{summary['id']}")).json()["data"]
        assert (series["price"], series["currency"]) == ("90.00", "PLN")
        assert (lesson["price"], lesson["currency"]) == ("90.00", "PLN")
        assert lesson["workspaceId"] == workspace["id"]

    # GIVEN a Zoom link generated for the form
    # WHEN the tutor creates a series with it
    # THEN every lesson has the same link
    async def test_shares_one_link_between_the_lessons(self, client, signed_in, series_payload):
        await client.post("/api/v1/lessons/series", json=series_payload | {"meetingUrl": ZOOM})

        lessons = await lessons_from_september(client)
        assert len(lessons) == 3
        for lesson in lessons:
            body = (await client.get(f"/api/v1/lessons/{lesson['id']}")).json()["data"]
            assert body["meetingUrl"] == ZOOM

    # GIVEN a signed-in tutor
    # WHEN the tutor creates the longest series, a lesson of 23 hours on each of 365 days
    # THEN all lessons are created, and the last one is exactly 52 weeks after the first
    async def test_creates_the_longest_series(self, client, signed_in, series_payload):
        change = {
            "weekdays": ["MO", "TU", "WE", "TH", "FR", "SA", "SU"],
            "lessonCount": 365,
            "durationMinutes": 1380,
        }

        response = await client.post("/api/v1/lessons/series", json=series_payload | change)

        assert response.status_code == 201
        assert response.json()["data"]["endDate"] == "2100-08-31"
        assert response.json()["data"]["remainingLessons"] == 365

    # GIVEN a class of the tutor
    # WHEN another tutor creates a series in it and in a class that does not exist
    # THEN both answers are the same 404, and no lesson is created
    async def test_hides_another_tutors_workspace(
        self, client, workspace, another_tutor, series_payload
    ):
        for workspace_id in (workspace["id"], str(uuid4())):
            response = await client.post(
                "/api/v1/lessons/series", json=series_payload | {"workspaceId": workspace_id}
            )

            assert response.status_code == 404
            assert error_body(response) == {
                "status": 404,
                "message": f"Workspace not found: {workspace_id}",
            }

        assert await lesson_count() == 0

    # GIVEN a signed-in tutor
    # WHEN the tutor creates a series with one wrong field
    # THEN the API answers 400 and names the field
    @pytest.mark.parametrize(
        ("change", "field"),
        [
            ({"weekdays": []}, "weekdays"),
            ({"weekdays": ["TU"] * 8}, "weekdays"),
            ({"weekdays": ["XX"]}, "weekdays.0"),
            ({"intervalWeeks": 0}, "intervalWeeks"),
            ({"intervalWeeks": 5}, "intervalWeeks"),
            ({"intervalWeeks": None}, "intervalWeeks"),
            ({"startTime": "17:00Z"}, "startTime"),
            ({"startTime": "17:00+02:00"}, "startTime"),
            ({"startTime": "24:00"}, "startTime"),
            ({"startTime": "17:00:30"}, "startTime"),
            ({"startTime": "17:00:00.5"}, "startTime"),
            ({"firstDate": "1999-12-31"}, "firstDate"),
            ({"firstDate": "9999-12-31"}, "firstDate"),
            ({"endDate": "9999-12-31", "lessonCount": None}, "endDate"),
            ({"lessonCount": 0}, "lessonCount"),
            ({"lessonCount": 366}, "lessonCount"),
            ({"durationMinutes": 0}, "durationMinutes"),
            ({"durationMinutes": 1381}, "durationMinutes"),
            ({"title": "x" * 256}, "title"),
        ],
        ids=[
            "no-weekdays",
            "eight-weekdays",
            "unknown-weekday",
            "interval-0",
            "interval-5",
            "no-interval",
            "time-in-utc",
            "time-with-offset",
            "time-after-midnight",
            "time-with-seconds",
            "time-with-a-fraction",
            "first-date-too-early",
            "first-date-too-late",
            "end-date-too-late",
            "count-0",
            "count-366",
            "zero-duration",
            "duration-over-23-hours",
            "long-title",
        ],
    )
    async def test_rejects_a_wrong_field(self, client, signed_in, series_payload, change, field):
        response = await client.post("/api/v1/lessons/series", json=series_payload | change)

        assert response.status_code == 400
        assert [error["field"] for error in response.json()["errors"]] == [field]

    # GIVEN a signed-in tutor
    # WHEN the tutor creates a series with two ends, without an end or with half a price
    # THEN the API answers 400 and says which fields belong together
    @pytest.mark.parametrize(
        ("change", "message"),
        [
            (
                {"endDate": "2099-09-30"},
                "exactly one of end date and lesson count must be given",
            ),
            (
                {"lessonCount": None},
                "exactly one of end date and lesson count must be given",
            ),
            ({"price": "150.00"}, "price and currency must be given together"),
        ],
        ids=["two-ends", "no-end", "price-without-currency"],
    )
    async def test_rejects_fields_that_do_not_fit_together(
        self, client, signed_in, series_payload, change, message
    ):
        response = await client.post("/api/v1/lessons/series", json=series_payload | change)

        assert response.status_code == 400
        assert response.json()["errors"] == [{"message": message}]

    # GIVEN a signed-in tutor
    # WHEN the tutor creates a series that ends before its first lesson or after 52 weeks
    # THEN the API answers 400, and nothing is saved
    @pytest.mark.parametrize(
        "change",
        [
            {"endDate": "2099-08-31", "lessonCount": None},
            {"weekdays": ["MO"], "endDate": "2099-09-06", "lessonCount": None},
            {"firstDate": "2098-09-02", "endDate": "2099-09-02", "lessonCount": None},
            {"weekdays": ["TU"], "lessonCount": 54},
            {"weekdays": ["TU"], "intervalWeeks": 4, "lessonCount": 365},
        ],
        ids=[
            "end-before-start",
            "no-weekday-before-end",
            "end-after-52-weeks",
            "count-after-52-weeks",
            "count-after-28-years",
        ],
    )
    async def test_rejects_a_wrong_period(self, client, signed_in, series_payload, change):
        response = await client.post("/api/v1/lessons/series", json=series_payload | change)

        assert response.status_code == 400
        assert error_body(response).keys() == {"status", "message"}
        assert await all_series(client) == []
        assert await lesson_count() == 0


class TestLessonSeriesConflicts:
    @pytest.fixture
    async def taken(self, client, signed_in, payload) -> list[dict]:
        starts = ["2099-09-01T14:30:00Z", "2099-09-08T15:30:00Z"]
        return [
            (await client.post("/api/v1/lessons", json=payload | {"scheduledStart": start})).json()[
                "data"
            ]
            for start in starts
        ]

    # GIVEN lessons that overlap the first and the last date of a series
    # WHEN the tutor creates the series
    # THEN the API answers 409 with both dates and the lessons in the way, and nothing is saved
    async def test_names_every_date_that_is_taken(self, client, taken, series_payload):
        response = await client.post("/api/v1/lessons/series", json=series_payload)

        assert response.status_code == 409
        assert response.json()["conflicts"] == [
            {"scheduledStart": "2099-09-01T15:00:00Z", "conflictingId": taken[0]["id"]},
            {"scheduledStart": "2099-09-08T15:00:00Z", "conflictingId": taken[1]["id"]},
        ]
        assert await all_series(client) == []
        assert await lesson_count() == 2

    # GIVEN lessons that overlap the first and the last date of a series
    # WHEN the tutor creates the series and skips the conflicts
    # THEN only the free date gets a lesson, and the rule of the series stays the same
    async def test_skips_the_dates_that_are_taken(self, client, taken, series_payload):
        response = await client.post(
            "/api/v1/lessons/series", params={"skipConflicts": "true"}, json=series_payload
        )

        assert response.status_code == 201
        body = response.json()["data"]
        assert (body["firstDate"], body["endDate"]) == ("2099-09-01", "2099-09-08")
        assert (body["nextLessonStart"], body["remainingLessons"]) == ("2099-09-03T15:00:00Z", 1)
        assert [
            (lesson["scheduledStart"], lesson["seriesId"])
            for lesson in await lessons_from_september(client)
        ] == [
            ("2099-09-01T14:30:00Z", None),
            ("2099-09-03T15:00:00Z", body["id"]),
            ("2099-09-08T15:30:00Z", None),
        ]

    # GIVEN a series
    # WHEN the tutor creates the same series again and skips the conflicts
    # THEN no date is left, and the API answers 409 with all dates and saves nothing
    async def test_refuses_a_series_without_a_free_date(self, client, series, series_payload):
        response = await client.post(
            "/api/v1/lessons/series", params={"skipConflicts": "true"}, json=series_payload
        )

        assert response.status_code == 409
        assert response.json()["conflicts"] == [
            {"scheduledStart": lesson["scheduledStart"], "conflictingId": lesson["id"]}
            for lesson in await lessons_from_september(client)
        ]
        assert [item["id"] for item in await all_series(client)] == [series["id"]]
        assert await lesson_count() == 3

    # GIVEN a cancelled lesson at the time of a series
    # WHEN the tutor creates the series
    # THEN the cancelled lesson is not in the way
    async def test_ignores_a_cancelled_lesson(self, client, lesson, series_payload):
        await client.patch(
            f"/api/v1/lessons/{lesson['id']}/status",
            json={"status": "CANCELLED", "chargeable": False},
        )

        response = await client.post(
            "/api/v1/lessons/series", json=series_payload | {"startTime": "19:00"}
        )

        assert response.status_code == 201
        assert response.json()["data"]["remainingLessons"] == 3

    # GIVEN a lesson of another tutor at the time of a series
    # WHEN the tutor creates the series
    # THEN the lesson of the other tutor is not in the way
    async def test_ignores_the_lessons_of_another_tutor(
        self, client, taken, another_tutor, series_payload
    ):
        response = await client.post("/api/v1/lessons/series", json=series_payload)

        assert response.status_code == 201

    # GIVEN two requests for the same series that both found the dates free
    # WHEN the first one is saved before the second one
    # THEN the second one gets a 409 with every date and the lessons of the first one
    async def test_answers_the_same_conflict_after_a_lost_race(
        self, client, signed_in, series_payload, overlap
    ):
        async def create():
            return await client.post("/api/v1/lessons/series", json=series_payload)

        first, second = await overlap(create, create)

        assert (first.status_code, second.status_code) == (201, 409)
        assert second.json()["conflicts"] == [
            {"scheduledStart": lesson["scheduledStart"], "conflictingId": lesson["id"]}
            for lesson in await lessons_from_september(client)
        ]
        assert await lesson_count() == 3


class TestGetLessonSeries:
    # GIVEN a series of the tutor
    # WHEN the tutor opens it by id and lists all series
    # THEN both return the series as it was created
    async def test_answers_the_series(self, client, series):
        response = await client.get(f"/api/v1/lessons/series/{series['id']}")

        assert response.status_code == 200
        assert response.json()["data"] == series
        assert await all_series(client) == [series]

    # GIVEN a finished series, one that starts in October and one that starts in September
    # WHEN the tutor lists the series
    # THEN they are ordered by the next lesson, and the finished one is last
    async def test_orders_the_series_by_the_next_lesson(self, client, signed_in, series_payload):
        for first_date in ("2020-09-01", "2099-10-01", "2099-09-01"):
            await client.post(
                "/api/v1/lessons/series", json=series_payload | {"firstDate": first_date}
            )

        listed = await all_series(client)

        assert [
            (item["nextLessonStart"], item["startedLessons"], item["remainingLessons"])
            for item in listed
        ] == [
            ("2099-09-01T15:00:00Z", 0, 3),
            ("2099-10-01T15:00:00Z", 0, 3),
            (None, 3, 0),
        ]

    # GIVEN a series whose first lesson is cancelled
    # WHEN the tutor opens the series
    # THEN the cancelled lesson is neither counted nor the next one
    async def test_leaves_out_a_cancelled_lesson(self, client, series):
        [first, *_] = await lessons_from_september(client)
        await client.patch(
            f"/api/v1/lessons/{first['id']}/status",
            json={"status": "CANCELLED", "chargeable": True},
        )

        body = (await client.get(f"/api/v1/lessons/series/{series['id']}")).json()["data"]

        assert body["nextLessonStart"] == "2099-09-03T15:00:00Z"
        assert (body["startedLessons"], body["remainingLessons"]) == (0, 2)

    # GIVEN a series of the tutor
    # WHEN another tutor opens it and one that does not exist, and lists all series
    # THEN both answers are the same 404, and the list is empty
    async def test_hides_another_tutors_series(self, client, series, another_tutor):
        for series_id in (series["id"], str(uuid4())):
            response = await client.get(f"/api/v1/lessons/series/{series_id}")

            assert response.status_code == 404
            assert error_body(response) == {
                "status": 404,
                "message": f"Lesson series not found: {series_id}",
            }

        assert await all_series(client) == []

    # GIVEN a signed-in tutor
    # WHEN the tutor opens a series by something that is not an id
    # THEN the API answers 400
    async def test_rejects_a_malformed_id(self, client, signed_in):
        assert (await client.get("/api/v1/lessons/series/first")).status_code == 400

    # GIVEN a signed-in student
    # WHEN the student creates, lists, opens, updates or deletes a series
    # THEN the API answers 403
    @pytest.mark.parametrize(
        ("method", "suffix"),
        [
            ("POST", ""),
            ("GET", ""),
            ("GET", f"/{uuid4()}"),
            ("PATCH", f"/{uuid4()}"),
            ("DELETE", f"/{uuid4()}"),
        ],
        ids=["create", "list", "get", "update", "delete"],
    )
    async def test_rejects_a_student(self, client, series_payload, method, suffix):
        sam = {"email": "sam@lumen.io", "password": "s3cret-password"}
        await client.post(
            "/api/v1/auth/register", json=sam | {"fullName": "Sam", "role": "STUDENT"}
        )
        await client.post("/api/v1/auth/login", json=sam)

        response = await client.request(
            method,
            f"/api/v1/lessons/series{suffix}",
            json=series_payload if method == "POST" else None,
        )

        assert response.status_code == 403

    # GIVEN a lesson that was created on its own
    # WHEN the tutor opens it and lists the lessons
    # THEN it has no series and is not an exception
    async def test_leaves_a_standalone_lesson_without_a_series(self, client, lesson):
        opened = (await client.get(f"/api/v1/lessons/{lesson['id']}")).json()["data"]
        [listed] = await lessons_from_september(client)

        for body in (lesson, opened, listed):
            assert body["seriesId"] is None
            assert body["isSeriesException"] is False


STARTS = [
    "2099-09-01T15:00:00Z",
    "2099-09-08T15:00:00Z",
    "2099-09-15T15:00:00Z",
    "2099-09-22T15:00:00Z",
]
CANCELLED = {"status": "CANCELLED", "chargeable": False}


@pytest.fixture
def weekly_payload(series_payload) -> dict:
    return series_payload | {"weekdays": ["TU"], "lessonCount": 4, "title": "Past simple"}


@pytest.fixture
async def weekly(client, signed_in, weekly_payload) -> list[dict]:
    await client.post("/api/v1/lessons/series", json=weekly_payload)
    return await lessons_from_september(client)


@pytest.fixture
def started_payload(weekly_payload) -> dict:
    next_lesson = utcnow().date() + timedelta(days=3)
    return weekly_payload | {
        "weekdays": [weekday_of(next_lesson)],
        "firstDate": (next_lesson - timedelta(weeks=2)).isoformat(),
    }


@pytest.fixture
async def started_weekly(client, signed_in, started_payload) -> list[dict]:
    await client.post("/api/v1/lessons/series", json=started_payload)
    return await lessons_around_now(client)


async def lessons_around_now(client) -> list[dict]:
    response = await client.get(
        "/api/v1/lessons",
        params={"from": starting_in(-timedelta(days=30)), "to": starting_in(timedelta(days=30))},
    )
    return response.json()["data"]


async def lesson_by_id(client, lesson_id: str) -> dict:
    return (await client.get(f"/api/v1/lessons/{lesson_id}")).json()["data"]


async def stored(client) -> tuple[list[dict], list[dict]]:
    return (
        [
            await lesson_by_id(client, lesson["id"])
            for lesson in [*await lessons_around_now(client), *await lessons_from_september(client)]
        ],
        await all_series(client),
    )


def starts(lessons: list[dict]) -> list[str]:
    return [lesson["scheduledStart"] for lesson in lessons]


def ids(lessons: list[dict]) -> list[str]:
    return [lesson["id"] for lesson in lessons]


def dates(lessons: list[dict]) -> list[date]:
    return [datetime.fromisoformat(start).date() for start in starts(lessons)]


def weekday_of(day: date) -> str:
    return ["MO", "TU", "WE", "TH", "FR", "SA", "SU"][day.weekday()]


def update_following(client, lesson: dict, change: dict, **params: str):
    return client.patch(
        f"/api/v1/lessons/{lesson['id']}", params={"scope": "following"} | params, json=change
    )


def delete_following(client, lesson: dict):
    return client.delete(f"/api/v1/lessons/{lesson['id']}", params={"scope": "following"})


class TestUpdateOneLessonOfASeries:
    # GIVEN a weekly series
    # WHEN the tutor updates one lesson without a scope, or with the scope of this lesson
    # THEN only this lesson changes and becomes an exception, and the series stays the same
    @pytest.mark.parametrize("params", [{}, {"scope": "this"}], ids=["default", "this"])
    async def test_changes_only_this_lesson(self, client, weekly, params):
        series = await all_series(client)
        change = {"title": "Exam", "scheduledStart": "2099-09-09T10:00:00Z"}

        response = await client.patch(
            f"/api/v1/lessons/{weekly[1]['id']}", params=params, json=change
        )

        assert response.status_code == 200
        changed = weekly[1] | change | {"isSeriesException": True}
        assert response.json()["data"].items() >= changed.items()
        assert await lessons_from_september(client) == [weekly[0], changed, *weekly[2:]]
        assert await all_series(client) == series

    # GIVEN a weekly series
    # WHEN the tutor cancels one lesson, or marks it as completed
    # THEN only the cancelled lesson becomes an exception
    @pytest.mark.parametrize(
        ("status", "is_exception"), [(CANCELLED, True), ({"status": "COMPLETED"}, False)]
    )
    async def test_marks_a_cancelled_lesson_as_an_exception(
        self, client, weekly, status, is_exception
    ):
        response = await client.patch(f"/api/v1/lessons/{weekly[1]['id']}/status", json=status)

        assert response.json()["data"]["isSeriesException"] is is_exception
        assert [lesson["isSeriesException"] for lesson in await lessons_from_september(client)] == [
            False,
            is_exception,
            False,
            False,
        ]


class TestUpdateFollowingLessons:
    # GIVEN a weekly series
    # WHEN the tutor changes the fields of its first lesson and the following ones
    # THEN the same lessons and the same series have the new values, and there is no second series
    async def test_changes_the_whole_series_in_place(self, client, weekly, workspace):
        change = {
            "workspaceId": workspace["id"],
            "title": "Present perfect",
            "description": "Bring the workbook",
            "meetingUrl": MEET,
            "price": "150.00",
            "currency": "PLN",
        }

        response = await update_following(client, weekly[0], change)

        assert response.status_code == 200
        assert response.json()["data"] == await lesson_by_id(client, weekly[0]["id"])
        lessons, [series] = await stored(client)
        assert (ids(lessons), starts(lessons)) == (ids(weekly), STARTS)
        for item in [series, *lessons]:
            assert item.items() >= change.items()
        assert {lesson["isSeriesException"] for lesson in lessons} == {False}
        assert (series["id"], series["firstDate"], series["endDate"]) == (
            weekly[0]["seriesId"],
            "2099-09-01",
            "2099-09-22",
        )

    # GIVEN a weekly series
    # WHEN the tutor changes the title from the third lesson on
    # THEN the first two lessons go to a new series that ends before, and the others keep the old id
    async def test_splits_the_series_in_the_middle(self, client, weekly):
        response = await update_following(client, weekly[2], {"title": "Present perfect"})

        assert response.json()["data"]["id"] == weekly[2]["id"]
        lessons, [earlier, later] = await stored(client)
        assert ids(lessons) == ids(weekly)
        assert later["id"] == weekly[0]["seriesId"]
        assert [(lesson["title"], lesson["seriesId"]) for lesson in lessons] == [
            *[("Past simple", earlier["id"])] * 2,
            *[("Present perfect", later["id"])] * 2,
        ]
        assert [
            (item["title"], item["firstDate"], item["endDate"], item["remainingLessons"])
            for item in (earlier, later)
        ] == [
            ("Past simple", "2099-09-01", "2099-09-08", 2),
            ("Present perfect", "2099-09-15", "2099-09-22", 2),
        ]

    # GIVEN a weekly series on Tuesdays
    # WHEN the tutor moves the second lesson and the following ones to Wednesday
    # THEN the first lesson stays, the same lessons are on Wednesdays up to the end of the series
    async def test_moves_the_lessons_to_another_weekday(self, client, weekly):
        response = await update_following(
            client, weekly[1], {"scheduledStart": "2099-09-09T15:00:00Z"}
        )

        assert response.status_code == 200
        lessons, [earlier, later] = await stored(client)
        assert ids(lessons) == ids(weekly[:3])
        assert starts(lessons) == [STARTS[0], "2099-09-09T15:00:00Z", "2099-09-16T15:00:00Z"]
        assert response.json()["data"] == lessons[1]
        assert [lesson["seriesId"] for lesson in lessons] == [
            earlier["id"],
            later["id"],
            later["id"],
        ]
        assert (earlier["weekdays"], earlier["endDate"]) == (["TU"], "2099-09-01")
        assert (later["weekdays"], later["firstDate"], later["endDate"]) == (
            ["WE"],
            "2099-09-09",
            "2099-09-22",
        )
        assert later["id"] == weekly[0]["seriesId"]

    # GIVEN a weekly series whose last three lessons were deleted by hand
    # WHEN the tutor moves the lesson that is left, with the following ones, to the next week
    # THEN the lesson is on its new date, and the other deleted lessons do not come back
    async def test_moves_a_lesson_to_a_date_without_one(self, client, weekly):
        for lesson in weekly[1:]:
            await client.delete(f"/api/v1/lessons/{lesson['id']}")

        response = await update_following(client, weekly[0], {"scheduledStart": STARTS[1]})

        assert response.status_code == 200
        assert response.json()["data"]["scheduledStart"] == STARTS[1]
        assert starts(await lessons_from_september(client)) == [STARTS[1]]

    # GIVEN a series in a class, with a student who is marked absent in the second lesson
    # WHEN the tutor moves all lessons to Wednesday, one hour later
    # THEN the lessons up to the end date keep their ids, and the absence is still there
    async def test_keeps_the_lessons_and_the_attendance(
        self, client, workspace, rostered_student, weekly_payload
    ):
        await client.post(
            f"/api/v1/workspaces/{workspace['id']}/students",
            json={"tutorStudentId": rostered_student},
        )
        await client.post(
            "/api/v1/lessons/series", json=weekly_payload | {"workspaceId": workspace["id"]}
        )
        before = await lessons_from_september(client)
        attendance = f"/api/v1/lessons/{before[1]['id']}/attendance"
        await client.put(f"{attendance}/{rostered_student}", json=ABSENT_MARK)

        await update_following(client, before[0], {"scheduledStart": "2099-09-02T16:00:00Z"})

        after = await lessons_from_september(client)
        assert ids(after) == ids(before[:3])
        assert starts(after) == [
            "2099-09-02T16:00:00Z",
            "2099-09-09T16:00:00Z",
            "2099-09-16T16:00:00Z",
        ]
        [participant] = (await client.get(attendance)).json()["data"]
        assert participant.items() >= ABSENT_MARK.items()
        [series] = await all_series(client)
        assert series["startTime"] == "18:00:00"

    # GIVEN lessons of two hours on every day of the week
    # WHEN the tutor moves them so far that each one reaches the old time of its neighbour
    # THEN all of them move, and no lesson is reported as taken
    @pytest.mark.parametrize(
        ("start_time", "new_start", "last_start"),
        [
            ("01:00", "2099-09-01T21:30:00Z", "2099-09-07T21:30:00Z"),
            ("23:30", "2099-08-31T23:00:00Z", "2099-09-06T23:00:00Z"),
        ],
        ids=["later", "earlier"],
    )
    async def test_moves_daily_lessons_across_each_other(
        self, client, signed_in, weekly_payload, start_time, new_start, last_start
    ):
        await client.post(
            "/api/v1/lessons/series",
            json=weekly_payload
            | {
                "weekdays": ["MO", "TU", "WE", "TH", "FR", "SA", "SU"],
                "lessonCount": 7,
                "startTime": start_time,
                "durationMinutes": 120,
            },
        )
        params = {"from": "2099-08-30T00:00:00Z", "to": "2099-09-30T00:00:00Z"}
        before = (await client.get("/api/v1/lessons", params=params)).json()["data"]

        response = await update_following(client, before[0], {"scheduledStart": new_start})

        assert response.status_code == 200
        after = (await client.get("/api/v1/lessons", params=params)).json()["data"]
        assert ids(after) == ids(before)
        assert (after[0]["scheduledStart"], after[-1]["scheduledStart"]) == (new_start, last_start)

    # GIVEN lessons of three hours that start at 23:00 on Mondays and Tuesdays
    # WHEN the tutor moves the Mondays to Wednesdays at 01:00
    # THEN both weekdays move, although each lesson enters the old time of the other one
    async def test_moves_two_weekdays_into_the_old_time_of_each_other(
        self, client, signed_in, weekly_payload
    ):
        await client.post(
            "/api/v1/lessons/series",
            json=weekly_payload
            | {
                "weekdays": ["MO", "TU"],
                "firstDate": "2099-09-07",
                "startTime": "23:00",
                "durationMinutes": 180,
            },
        )
        before = await lessons_from_september(client)

        response = await update_following(
            client, before[0], {"scheduledStart": "2099-09-08T23:00:00Z"}
        )

        assert response.status_code == 200
        assert [
            (lesson["id"], lesson["scheduledStart"])
            for lesson in await lessons_from_september(client)
        ] == [
            (before[1]["id"], "2099-09-07T23:00:00Z"),
            (before[0]["id"], "2099-09-08T23:00:00Z"),
            (before[3]["id"], "2099-09-14T23:00:00Z"),
        ]

    # GIVEN a weekly series with two started lessons and two upcoming ones
    # WHEN the tutor changes the title from an upcoming lesson, or from a started one
    # THEN only the upcoming lessons change, the first of them is returned, and there is no split
    @pytest.mark.parametrize("opened", [2, 0], ids=["upcoming", "started"])
    async def test_leaves_started_lessons_alone(self, client, started_weekly, opened):
        response = await update_following(client, started_weekly[opened], {"title": "Exam"})

        assert response.status_code == 200
        assert response.json()["data"]["id"] == started_weekly[2]["id"]
        lessons, [series] = await stored(client)
        assert ids(lessons) == ids(started_weekly)
        assert [lesson["title"] for lesson in lessons] == ["Past simple"] * 2 + ["Exam"] * 2
        assert (series["title"], series["startedLessons"], series["remainingLessons"]) == (
            "Exam",
            2,
            2,
        )

    # GIVEN a weekly series with two started lessons and two upcoming ones
    # WHEN the tutor changes the duration of the upcoming ones
    # THEN the started lessons go to a series of their own with the old duration
    async def test_splits_off_the_started_lessons(self, client, started_weekly):
        await update_following(client, started_weekly[2], {"durationMinutes": 90})

        lessons, [later, earlier] = await stored(client)
        assert ids(lessons) == ids(started_weekly)
        assert [(lesson["durationMinutes"], lesson["seriesId"]) for lesson in lessons] == [
            *[(60, earlier["id"])] * 2,
            *[(90, later["id"])] * 2,
        ]
        assert [(item["durationMinutes"], item["startedLessons"]) for item in (earlier, later)] == [
            (60, 2),
            (90, 0),
        ]
        assert later["id"] == started_weekly[0]["seriesId"]

    # GIVEN a series whose third lesson was cancelled and whose second one was moved on its own
    # WHEN the tutor changes the title and the time of all lessons
    # THEN these two lessons keep their values, and the others change
    async def test_keeps_the_exceptions(self, client, weekly):
        await client.patch(
            f"/api/v1/lessons/{weekly[1]['id']}",
            json={"title": "Exam", "scheduledStart": "2099-09-09T10:00:00Z"},
        )
        await client.patch(f"/api/v1/lessons/{weekly[2]['id']}/status", json=CANCELLED)
        exceptions = [await lesson_by_id(client, lesson["id"]) for lesson in weekly[1:3]]

        await update_following(
            client,
            weekly[0],
            {"title": "Present perfect", "scheduledStart": "2099-09-01T16:00:00Z"},
        )

        lessons, [_] = await stored(client)
        assert lessons[1:3] == exceptions
        assert [(lesson["title"], lesson["scheduledStart"]) for lesson in lessons[::3]] == [
            ("Present perfect", "2099-09-01T16:00:00Z"),
            ("Present perfect", "2099-09-22T16:00:00Z"),
        ]

    # GIVEN a series whose second lesson was moved on its own
    # WHEN the tutor opens this lesson and changes the title of the following ones
    # THEN this lesson changes too and is returned, and it stays an exception at its own time
    async def test_changes_an_opened_exception(self, client, weekly):
        moved = {"scheduledStart": "2099-09-09T10:00:00Z"}
        await client.patch(f"/api/v1/lessons/{weekly[1]['id']}", json=moved)

        response = await update_following(client, weekly[1], {"title": "Exam"})

        body = response.json()["data"]
        assert body.items() >= ({"id": weekly[1]["id"], "isSeriesException": True} | moved).items()
        lessons, [earlier, later] = await stored(client)
        assert [lesson["title"] for lesson in lessons] == ["Past simple", *["Exam"] * 3]
        assert lessons[1] == body
        assert [lesson["seriesId"] for lesson in lessons] == [
            earlier["id"],
            *[later["id"]] * 3,
        ]

    # GIVEN a weekly series on Tuesdays and Thursdays, or a lesson without a series
    # WHEN the tutor asks for a change that the series cannot take
    # THEN the API answers 400 with a message, and nothing changes
    @pytest.mark.parametrize(
        ("opened", "change"),
        [
            (0, {"scheduledStart": "2020-09-01T15:00:00Z"}),
            (0, {"scheduledStart": "2099-09-03T15:00:00Z"}),
            (0, {"scheduledStart": "2099-09-01T15:00:30Z"}),
            (0, {"scheduledStart": "2099-09-30T15:00:00Z"}),
            (2, {"scheduledStart": "2099-09-02T15:00:00Z"}),
            (1, {"scheduledStart": "2099-09-04T15:00:00Z"}),
            (0, {"durationMinutes": 1381}),
            (3, {"title": "Exam"}),
        ],
        ids=[
            "past",
            "taken-weekday",
            "seconds",
            "after-the-end",
            "before-an-earlier-lesson",
            "exception",
            "too-long",
            "no-series",
        ],
    )
    async def test_refuses_a_forbidden_change(
        self, client, signed_in, series_payload, payload, opened, change
    ):
        await client.post("/api/v1/lessons/series", json=series_payload)
        await client.post(
            "/api/v1/lessons", json=payload | {"scheduledStart": "2099-09-20T10:00:00Z"}
        )
        lessons = await lessons_from_september(client)
        await client.patch(f"/api/v1/lessons/{lessons[1]['id']}", json={"title": "Exam"})
        before = await stored(client)

        response = await update_following(client, lessons[opened], change)

        assert response.status_code == 400
        assert error_body(response).keys() == {"status", "message"}
        assert await stored(client) == before

    # GIVEN a series whose lessons have all started
    # WHEN the tutor changes the following lessons or deletes them
    # THEN the API answers 400, and nothing changes
    async def test_refuses_a_finished_series(self, client, signed_in, weekly_payload):
        first_date = (utcnow() - timedelta(days=20)).date().isoformat()
        await client.post(
            "/api/v1/lessons/series",
            json=weekly_payload | {"firstDate": first_date, "lessonCount": 1},
        )
        before = await stored(client)
        [lesson] = before[0]

        updated = await update_following(client, lesson, {"title": "Exam"})
        deleted = await delete_following(client, lesson)

        assert (updated.status_code, deleted.status_code) == (400, 400)
        assert await stored(client) == before

    # GIVEN a weekly series
    # WHEN the tutor updates or deletes a lesson with a scope that does not exist
    # THEN the API answers 400 and names the field, and nothing changes
    @pytest.mark.parametrize("method", ["PATCH", "DELETE"])
    async def test_rejects_an_unknown_scope(self, client, weekly, method):
        response = await client.request(
            method,
            f"/api/v1/lessons/{weekly[0]['id']}",
            params={"scope": "all"},
            json={"title": "Exam"} if method == "PATCH" else None,
        )

        assert response.status_code == 400
        assert [error["field"] for error in response.json()["errors"]] == ["scope"]
        assert await lessons_from_september(client) == weekly

    # GIVEN a class of another tutor
    # WHEN the tutor moves the following lessons to it and to a class that does not exist
    # THEN both answers are the same 404, and nothing changes
    async def test_hides_another_tutors_workspace(
        self, client, workspace, another_tutor, weekly_payload
    ):
        await client.post("/api/v1/lessons/series", json=weekly_payload)
        lessons = await lessons_from_september(client)

        for workspace_id in (workspace["id"], str(uuid4())):
            response = await update_following(client, lessons[0], {"workspaceId": workspace_id})

            assert response.status_code == 404
            assert response.json()["message"] == f"Workspace not found: {workspace_id}"

        assert await lessons_from_september(client) == lessons


class TestFollowingLessonsConflicts:
    @pytest.fixture
    async def taken(self, client, weekly, payload) -> list[dict]:
        return [
            (await client.post("/api/v1/lessons", json=payload | {"scheduledStart": start})).json()[
                "data"
            ]
            for start in ("2099-09-08T17:30:00Z", "2099-09-22T16:30:00Z")
        ]

    # GIVEN a weekly series, and two other lessons at the time it moves to
    # WHEN the tutor moves the following lessons from the first one on
    # THEN the API answers 409 with both dates and the lessons in the way, and nothing changes
    async def test_names_every_date_that_is_taken(self, client, weekly, taken):
        before = await stored(client)

        response = await update_following(
            client, weekly[0], {"scheduledStart": "2099-09-01T17:00:00Z"}
        )

        assert response.status_code == 409
        assert response.json()["conflicts"] == [
            {"scheduledStart": "2099-09-08T17:00:00Z", "conflictingId": taken[0]["id"]},
            {"scheduledStart": "2099-09-22T17:00:00Z", "conflictingId": taken[1]["id"]},
        ]
        assert await stored(client) == before

    # GIVEN a weekly series, and other lessons at the time and on the weekday it moves to
    # WHEN the tutor moves the second lesson and the following ones to Wednesday
    # THEN the split, the deletion and the new dates are all taken back after the 409
    async def test_takes_back_a_split_after_a_conflict(self, client, weekly, payload):
        await client.post(
            "/api/v1/lessons", json=payload | {"scheduledStart": "2099-09-16T15:30:00Z"}
        )
        before = await stored(client)

        response = await update_following(
            client, weekly[1], {"scheduledStart": "2099-09-09T15:00:00Z"}
        )

        assert response.status_code == 409
        assert [item["scheduledStart"] for item in response.json()["conflicts"]] == [
            "2099-09-16T15:00:00Z"
        ]
        assert await stored(client) == before

    # GIVEN a weekly series, and two other lessons at the time it moves to
    # WHEN the tutor moves the following lessons and skips the conflicts
    # THEN the free dates move, and the taken dates have no lesson of the series
    async def test_skips_the_dates_that_are_taken(self, client, weekly, taken):
        response = await update_following(
            client, weekly[0], {"scheduledStart": "2099-09-01T17:00:00Z"}, skipConflicts="true"
        )

        assert response.status_code == 200
        assert response.json()["data"]["id"] == weekly[0]["id"]
        assert [
            (lesson["id"], lesson["scheduledStart"])
            for lesson in await lessons_from_september(client)
        ] == [
            (weekly[0]["id"], "2099-09-01T17:00:00Z"),
            (taken[0]["id"], "2099-09-08T17:30:00Z"),
            (weekly[2]["id"], "2099-09-15T17:00:00Z"),
            (taken[1]["id"], "2099-09-22T16:30:00Z"),
        ]

    # GIVEN the last lesson of a series, and another lesson at the time it moves to
    # WHEN the tutor moves it and skips the conflicts
    # THEN no date is left, and the API answers 409 and changes nothing
    async def test_refuses_a_change_without_a_free_date(self, client, weekly, taken):
        before = await stored(client)

        response = await update_following(
            client, weekly[3], {"scheduledStart": "2099-09-22T17:00:00Z"}, skipConflicts="true"
        )

        assert response.status_code == 409
        assert response.json()["conflicts"] == [
            {"scheduledStart": "2099-09-22T17:00:00Z", "conflictingId": taken[1]["id"]}
        ]
        assert await stored(client) == before

    # GIVEN an opened lesson that was moved on its own, with another lesson right after it
    # WHEN the tutor makes the following lessons longer and skips the conflicts
    # THEN the API answers 409 with the lesson in the way, and nothing changes
    async def test_reports_the_overlap_of_an_opened_exception(self, client, weekly, payload):
        await client.patch(
            f"/api/v1/lessons/{weekly[1]['id']}", json={"scheduledStart": "2099-09-09T10:00:00Z"}
        )
        neighbour = await client.post(
            "/api/v1/lessons", json=payload | {"scheduledStart": "2099-09-09T11:00:00Z"}
        )
        before = await stored(client)

        response = await update_following(
            client, weekly[1], {"durationMinutes": 90}, skipConflicts="true"
        )

        assert response.status_code == 409
        assert response.json()["conflictingId"] == neighbour.json()["data"]["id"]
        assert await stored(client) == before


class TestDeleteLessonsOfASeries:
    # GIVEN a weekly series
    # WHEN the tutor deletes one lesson without a scope, or with the scope of this lesson
    # THEN only this lesson is gone, and the rule of the series stays the same
    @pytest.mark.parametrize("params", [{}, {"scope": "this"}], ids=["default", "this"])
    async def test_deletes_only_this_lesson(self, client, weekly, params):
        response = await client.delete(f"/api/v1/lessons/{weekly[3]['id']}", params=params)

        assert response.status_code == 204
        assert await lessons_from_september(client) == weekly[:3]
        [series] = await all_series(client)
        assert (series["endDate"], series["remainingLessons"]) == ("2099-09-22", 3)

    # GIVEN a series whose third lesson was changed and whose fourth one was cancelled
    # WHEN the tutor deletes the second lesson and the following ones
    # THEN only the first lesson is left, and the series ends on its date
    async def test_deletes_the_following_lessons(self, client, weekly):
        await client.patch(f"/api/v1/lessons/{weekly[2]['id']}", json={"title": "Exam"})
        await client.patch(f"/api/v1/lessons/{weekly[3]['id']}/status", json=CANCELLED)

        response = await delete_following(client, weekly[1])

        assert response.status_code == 204
        assert await lessons_from_september(client) == weekly[:1]
        [series] = await all_series(client)
        assert (series["id"], series["endDate"]) == (weekly[0]["seriesId"], "2099-09-01")

    # GIVEN a weekly series
    # WHEN the tutor deletes its lessons one by one, or the first one with the following ones
    # THEN the series is gone with the last lesson
    @pytest.mark.parametrize("scope", ["this", "following"])
    async def test_deletes_a_series_without_lessons(self, client, weekly, scope):
        for lesson in weekly if scope == "this" else weekly[:1]:
            assert len(await all_series(client)) == 1
            await client.delete(f"/api/v1/lessons/{lesson['id']}", params={"scope": scope})

        assert await all_series(client) == []
        assert await lesson_count() == 0

    # GIVEN a weekly series with two started lessons and two upcoming ones
    # WHEN the tutor deletes the first lesson with the following ones
    # THEN the started lessons stay, and the series ends with them
    async def test_keeps_the_started_lessons(self, client, started_weekly):
        response = await delete_following(client, started_weekly[0])

        assert response.status_code == 204
        assert await lessons_around_now(client) == started_weekly[:2]
        [series] = await all_series(client)
        assert (series["startedLessons"], series["remainingLessons"]) == (2, 0)

    # GIVEN a lesson without a series
    # WHEN the tutor deletes it with the following ones
    # THEN the API answers 400, and the lesson stays
    async def test_refuses_a_lesson_without_a_series(self, client, lesson):
        response = await delete_following(client, lesson)

        assert response.status_code == 400
        assert await lesson_count() == 1


class TestFollowingLessonsOfAnotherRequest:
    # GIVEN a weekly series of the tutor
    # WHEN another tutor updates or deletes its following lessons and those of an unknown lesson
    # THEN both answers are the same 404, and the series of the first tutor stays the same
    @pytest.mark.parametrize("method", ["PATCH", "DELETE"])
    async def test_hides_another_tutors_lesson(
        self, client, weekly, signed_in, another_tutor, method
    ):
        for lesson_id in (weekly[0]["id"], str(uuid4())):
            response = await client.request(
                method,
                f"/api/v1/lessons/{lesson_id}",
                params={"scope": "following"},
                json={"title": "Taken"} if method == "PATCH" else None,
            )

            assert response.status_code == 404
            assert response.json()["message"] == f"Lesson not found: {lesson_id}"

        await client.post("/api/v1/auth/login", json=signed_in)
        assert await lessons_from_september(client) == weekly

    # GIVEN two requests that change different fields of the same series at the same time
    # WHEN the first one is saved while the second one waits
    # THEN the series and its lessons have both changes
    async def test_keeps_both_simultaneous_updates(self, client, weekly, overlap):
        first, second = await overlap(
            lambda: update_following(client, weekly[0], {"title": "Exam"}),
            lambda: update_following(client, weekly[0], {"description": "Bring the workbook"}),
        )

        assert (first.status_code, second.status_code) == (200, 200)
        lessons, [series] = await stored(client)
        assert len(lessons) == 4
        for item in [series, *lessons]:
            assert (item["title"], item["description"]) == ("Exam", "Bring the workbook")

    # GIVEN a request that deletes the following lessons, and one that updates them
    # WHEN the update waits until the lessons are deleted
    # THEN the update answers 404, and no lesson comes back
    async def test_does_not_bring_back_deleted_lessons(self, client, weekly, overlap):
        deleted, updated = await overlap(
            lambda: delete_following(client, weekly[1]),
            lambda: update_following(client, weekly[2], {"scheduledStart": "2099-09-16T15:00:00Z"}),
        )

        assert (deleted.status_code, updated.status_code) == (204, 404)
        assert updated.json()["message"] == f"Lesson not found: {weekly[2]['id']}"
        assert await lessons_from_september(client) == weekly[:1]

    # GIVEN a series with one lesson left
    # WHEN the tutor deletes this lesson, and updates it with the following ones at the same time
    # THEN the update waits and answers 404, and the lesson and the series are gone
    async def test_updates_while_the_last_lesson_is_deleted(self, client, weekly, overlap):
        for lesson in weekly[1:]:
            await client.delete(f"/api/v1/lessons/{lesson['id']}")

        deleted, updated = await overlap(
            lambda: client.delete(f"/api/v1/lessons/{weekly[0]['id']}"),
            lambda: update_following(client, weekly[0], {"title": "Exam"}),
            at=(SqlAlchemyLessonRepository, "delete"),
            before=False,
        )

        assert (deleted.status_code, updated.status_code) == (204, 404)
        assert await lesson_count() == 0
        assert await all_series(client) == []

    # GIVEN a series with two lessons left
    # WHEN the tutor deletes both of them on their own at the same time
    # THEN the series is gone with them
    async def test_deletes_the_series_after_two_simultaneous_deletions(
        self, client, weekly, overlap
    ):
        await delete_following(client, weekly[2])

        first, second = await overlap(
            lambda: client.delete(f"/api/v1/lessons/{weekly[0]['id']}"),
            lambda: client.delete(f"/api/v1/lessons/{weekly[1]['id']}"),
        )

        assert (first.status_code, second.status_code) == (204, 204)
        assert await lesson_count() == 0
        assert await all_series(client) == []


def update_series(client, series_id: str, change: dict, **params: str):
    return client.patch(f"/api/v1/lessons/series/{series_id}", params=params, json=change)


def delete_series(client, series_id: str, lessons: str):
    return client.delete(f"/api/v1/lessons/series/{series_id}", params={"lessons": lessons})


def standalone(lessons: list[dict]) -> list[dict]:
    return [lesson | {"seriesId": None, "isSeriesException": False} for lesson in lessons]


class TestUpdateLessonSeries:
    # GIVEN a weekly series with two started lessons and two upcoming ones
    # WHEN the tutor sends all fields of the series back, with the same rule and new values
    # THEN the same series and its upcoming lessons have them, and the started lessons do not
    async def test_changes_the_series_in_place(self, client, started_weekly, workspace):
        before, [series] = await stored(client)
        change = {
            "workspaceId": workspace["id"],
            "title": "Present perfect",
            "description": "Bring the workbook",
            "meetingUrl": MEET,
            "price": "150.00",
            "currency": "PLN",
        }

        response = await update_series(client, series["id"], series | change)

        assert response.status_code == 200
        lessons, [updated] = await stored(client)
        assert response.json()["data"] == updated
        assert updated == series | change | {"updatedAt": updated["updatedAt"]}
        assert lessons == [
            *before[:2],
            *[
                old | change | {"updatedAt": new["updatedAt"]}
                for old, new in zip(before[2:], lessons[2:], strict=True)
            ],
        ]

    # GIVEN a weekly series on Tuesdays that has not started
    # WHEN the tutor changes it to Tuesdays and Thursdays of every second week
    # THEN the lessons on common dates keep their ids, and the other dates are deleted or created
    async def test_changes_the_weekdays_and_the_interval(self, client, weekly):
        change = {"weekdays": ["TU", "TH"], "intervalWeeks": 2}

        response = await update_series(client, weekly[0]["seriesId"], change)

        assert response.status_code == 200
        lessons, [series] = await stored(client)
        assert series.items() >= change.items()
        assert starts(lessons) == [
            "2099-09-01T15:00:00Z",
            "2099-09-03T15:00:00Z",
            "2099-09-15T15:00:00Z",
            "2099-09-17T15:00:00Z",
        ]
        assert ids(lessons[::2]) == ids(weekly[::2])
        assert {(lesson["seriesId"], lesson["title"]) for lesson in lessons} == {
            (series["id"], "Past simple")
        }

    # GIVEN a weekly series with two started lessons and two upcoming ones
    # WHEN the tutor adds the next day of the week
    # THEN the started lessons go to a series of their own, and the other ones keep the series id
    async def test_splits_off_the_started_lessons(self, client, started_weekly):
        days = dates(started_weekly)
        new_day = days[2] + timedelta(days=1)
        weekdays = [weekday_of(days[2]), weekday_of(new_day)]

        response = await update_series(
            client, started_weekly[0]["seriesId"], {"weekdays": weekdays}
        )

        assert response.status_code == 200
        lessons, [later, earlier] = await stored(client)
        assert response.json()["data"] == later
        assert later["id"] == started_weekly[0]["seriesId"]
        assert dates(lessons) == [*days[:3], new_day, days[3]]
        assert ids([*lessons[:3], lessons[4]]) == ids(started_weekly)
        assert [lesson["seriesId"] for lesson in lessons] == [
            *[earlier["id"]] * 2,
            *[later["id"]] * 3,
        ]
        assert (earlier["weekdays"], earlier["endDate"]) == (weekdays[:1], days[1].isoformat())
        assert set(later["weekdays"]) == set(weekdays)
        assert (later["firstDate"], later["endDate"]) == (days[2].isoformat(), days[3].isoformat())

    # GIVEN a weekly series with two started lessons and two upcoming ones
    # WHEN the tutor moves its end one week later or one week earlier
    # THEN one lesson is created or deleted, the others keep their ids, and there is no split
    @pytest.mark.parametrize("weeks", [1, -1], ids=["later", "earlier"])
    async def test_moves_the_end(self, client, started_weekly, weeks):
        first_day, *_, last_day = dates(started_weekly)
        end_date = (last_day + timedelta(weeks=weeks)).isoformat()

        response = await update_series(client, started_weekly[0]["seriesId"], {"endDate": end_date})

        assert response.status_code == 200
        assert response.json()["data"]["endDate"] == end_date
        lessons, [_] = await stored(client)
        assert dates(lessons) == [first_day + timedelta(weeks=week) for week in range(4 + weeks)]
        assert ids(lessons[:4]) == ids(started_weekly[: len(lessons)])

    # GIVEN a series whose only lesson took place four days ago
    # WHEN the tutor changes the title and moves the end two weeks after this lesson
    # THEN the series gets two upcoming lessons with the new title, and the old lesson stays
    async def test_extends_a_finished_series(self, client, signed_in, weekly_payload):
        first_day = utcnow().date() - timedelta(days=4)
        response = await client.post(
            "/api/v1/lessons/series",
            json=weekly_payload
            | {
                "weekdays": [weekday_of(first_day)],
                "firstDate": first_day.isoformat(),
                "lessonCount": 1,
            },
        )
        series_id = response.json()["data"]["id"]
        [finished], _ = await stored(client)
        end_date = (first_day + timedelta(weeks=2)).isoformat()

        response = await update_series(client, series_id, {"title": "Exam", "endDate": end_date})

        assert response.status_code == 200
        lessons, [series] = await stored(client)
        assert lessons[0] == finished
        assert [(lesson["title"], lesson["seriesId"]) for lesson in lessons[1:]] == [
            ("Exam", series_id)
        ] * 2
        assert (series["startedLessons"], series["remainingLessons"]) == (1, 2)

    # GIVEN a series in a class, with a student who is marked absent in the second lesson
    # WHEN the tutor moves the series one hour later
    # THEN the lessons are at the new time with their old ids, and the absence is still there
    async def test_keeps_the_lessons_and_the_attendance(
        self, client, workspace, rostered_student, weekly_payload
    ):
        await client.post(
            f"/api/v1/workspaces/{workspace['id']}/students",
            json={"tutorStudentId": rostered_student},
        )
        await client.post(
            "/api/v1/lessons/series", json=weekly_payload | {"workspaceId": workspace["id"]}
        )
        before = await lessons_from_september(client)
        attendance = f"/api/v1/lessons/{before[1]['id']}/attendance"
        await client.put(f"{attendance}/{rostered_student}", json=ABSENT_MARK)

        response = await update_series(client, before[0]["seriesId"], {"startTime": "18:00"})

        assert response.json()["data"]["startTime"] == "18:00:00"
        after = await lessons_from_september(client)
        assert ids(after) == ids(before)
        assert starts(after) == [
            "2099-09-01T16:00:00Z",
            "2099-09-08T16:00:00Z",
            "2099-09-15T16:00:00Z",
            "2099-09-22T16:00:00Z",
        ]
        [participant] = (await client.get(attendance)).json()["data"]
        assert participant.items() >= ABSENT_MARK.items()

    # GIVEN a series whose second lesson was moved on its own and whose last one was cancelled
    # WHEN the tutor changes the title and the time, and ends the series before the third lesson
    # THEN these two lessons keep their values, the first one changes, and the third one is deleted
    async def test_keeps_the_exceptions(self, client, weekly):
        await client.patch(
            f"/api/v1/lessons/{weekly[1]['id']}", json={"scheduledStart": "2099-09-09T10:00:00Z"}
        )
        await client.patch(f"/api/v1/lessons/{weekly[3]['id']}/status", json=CANCELLED)
        exceptions = [await lesson_by_id(client, lesson["id"]) for lesson in weekly[1::2]]

        response = await update_series(
            client,
            weekly[0]["seriesId"],
            {"title": "Exam", "startTime": "18:00", "endDate": "2099-09-14"},
        )

        assert response.status_code == 200
        [first, *others], [_] = await stored(client)
        assert (first["id"], first["title"], first["scheduledStart"]) == (
            weekly[0]["id"],
            "Exam",
            "2099-09-01T16:00:00Z",
        )
        assert others == exceptions

    # GIVEN a weekly series
    # WHEN the tutor updates it with one wrong field
    # THEN the API answers 400 and names the field
    @pytest.mark.parametrize(
        ("change", "field"),
        [
            ({"weekdays": None}, "weekdays"),
            ({"weekdays": []}, "weekdays"),
            ({"intervalWeeks": None}, "intervalWeeks"),
            ({"intervalWeeks": 5}, "intervalWeeks"),
            ({"startTime": None}, "startTime"),
            ({"startTime": "17:00+02:00"}, "startTime"),
            ({"endDate": None}, "endDate"),
            ({"endDate": "9999-12-31"}, "endDate"),
            ({"durationMinutes": None}, "durationMinutes"),
            ({"durationMinutes": 1381}, "durationMinutes"),
            ({"title": ""}, "title"),
        ],
        ids=[
            "null-weekdays",
            "no-weekdays",
            "null-interval",
            "interval-5",
            "null-time",
            "time-with-offset",
            "null-end-date",
            "end-date-too-late",
            "null-duration",
            "duration-over-23-hours",
            "empty-title",
        ],
    )
    async def test_rejects_a_wrong_field(self, client, weekly, change, field):
        response = await update_series(client, weekly[0]["seriesId"], change)

        assert response.status_code == 400
        assert [error["field"] for error in response.json()["errors"]] == [field]

    # GIVEN a series of four lessons that has not started
    # WHEN the tutor asks for a rule that the series cannot have
    # THEN the API answers 400 with a message, and nothing changes
    @pytest.mark.parametrize(
        ("created", "change"),
        [
            ({}, {"endDate": "2020-01-01"}),
            ({}, {"endDate": "2099-08-31"}),
            ({"firstDate": "2098-12-01"}, {"endDate": "2099-12-31"}),
            ({}, {"weekdays": ["WE"], "endDate": "2099-09-01"}),
            ({"weekdays": ["SU"], "firstDate": "2099-03-29"}, {"startTime": "02:30"}),
        ],
        ids=[
            "end-in-the-past",
            "end-before-the-first-lesson",
            "end-after-52-weeks",
            "no-new-weekday-before-the-end",
            "time-skipped-by-the-clock-change",
        ],
    )
    async def test_refuses_a_forbidden_change(
        self, client, signed_in, weekly_payload, created, change
    ):
        await client.post("/api/v1/lessons/series", json=weekly_payload | created)
        before = await stored(client)
        [series] = before[1]

        response = await update_series(client, series["id"], change)

        assert response.status_code == 400
        assert error_body(response).keys() == {"status", "message"}
        assert await stored(client) == before
        assert await lesson_count() == 4

    # GIVEN a class of another tutor
    # WHEN the tutor moves a series to it and to a class that does not exist
    # THEN both answers are the same 404, and nothing changes
    async def test_hides_another_tutors_workspace(
        self, client, workspace, another_tutor, weekly_payload
    ):
        await client.post("/api/v1/lessons/series", json=weekly_payload)
        before = await stored(client)
        [series] = before[1]

        for workspace_id in (workspace["id"], str(uuid4())):
            response = await update_series(client, series["id"], {"workspaceId": workspace_id})

            assert response.status_code == 404
            assert response.json()["message"] == f"Workspace not found: {workspace_id}"

        assert await stored(client) == before


class TestUpdateLessonSeriesConflicts:
    @pytest.fixture
    def change(self) -> dict:
        return {"weekdays": ["TU", "TH"], "startTime": "19:00"}

    @pytest.fixture
    async def taken(self, client, weekly, payload) -> list[dict]:
        return [
            (await client.post("/api/v1/lessons", json=payload | {"scheduledStart": start})).json()[
                "data"
            ]
            for start in ("2099-09-08T17:30:00Z", "2099-09-10T16:30:00Z")
        ]

    # GIVEN a series on Tuesdays, and two other lessons, on a Tuesday and on a Thursday
    # WHEN the tutor adds Thursdays and moves the series to the time of these lessons
    # THEN the API answers 409 with both dates and the lessons in the way, and nothing changes
    async def test_names_every_date_that_is_taken(self, client, weekly, taken, change):
        before = await stored(client)

        response = await update_series(client, weekly[0]["seriesId"], change)

        assert response.status_code == 409
        assert response.json()["conflicts"] == [
            {"scheduledStart": "2099-09-08T17:00:00Z", "conflictingId": taken[0]["id"]},
            {"scheduledStart": "2099-09-10T17:00:00Z", "conflictingId": taken[1]["id"]},
        ]
        assert await stored(client) == before

    # GIVEN a series on Tuesdays, and two other lessons, on a Tuesday and on a Thursday
    # WHEN the tutor makes the same change and skips the conflicts
    # THEN the free dates have a lesson, and the taken ones have no lesson of the series
    async def test_skips_the_dates_that_are_taken(self, client, weekly, taken, change):
        response = await update_series(client, weekly[0]["seriesId"], change, skipConflicts="true")

        assert response.status_code == 200
        assert response.json()["data"]["remainingLessons"] == 5
        lessons = await lessons_from_september(client)
        assert starts(lessons) == [
            "2099-09-01T17:00:00Z",
            "2099-09-03T17:00:00Z",
            "2099-09-08T17:30:00Z",
            "2099-09-10T16:30:00Z",
            "2099-09-15T17:00:00Z",
            "2099-09-17T17:00:00Z",
            "2099-09-22T17:00:00Z",
        ]
        assert lessons[2:4] == [
            lesson for lesson in lessons if lesson["seriesId"] != weekly[0]["seriesId"]
        ]
        assert ids(lessons[2:4]) == ids(taken)
        assert ids([lessons[0], lessons[4], lessons[6]]) == ids([weekly[0], *weekly[2:]])

    # GIVEN a series with started lessons, and another lesson right after the next one
    # WHEN the tutor makes the lessons of the series longer
    # THEN the API answers 409, and the split into two series is taken back
    async def test_takes_back_a_split_after_a_conflict(self, client, started_weekly, payload):
        next_start = datetime.fromisoformat(started_weekly[2]["scheduledStart"])
        neighbour = await client.post(
            "/api/v1/lessons",
            json=payload | {"scheduledStart": (next_start + timedelta(hours=1)).isoformat()},
        )
        before = await stored(client)

        response = await update_series(
            client, started_weekly[0]["seriesId"], {"durationMinutes": 90}
        )

        assert response.status_code == 409
        assert response.json()["conflicts"] == [
            {
                "scheduledStart": started_weekly[2]["scheduledStart"],
                "conflictingId": neighbour.json()["data"]["id"],
            }
        ]
        assert await stored(client) == before


class TestDeleteLessonSeries:
    # GIVEN a series with two started lessons, a changed, a cancelled and a regular upcoming one
    # WHEN the tutor deletes the series with its upcoming lessons, or keeps them
    # THEN the lessons that stay have no series, and the charge and the absence are still there
    @pytest.mark.parametrize(("action", "left"), [("delete", 2), ("keep", 5)])
    async def test_deletes_the_series(
        self, client, workspace, rostered_student, started_payload, action, left
    ):
        await store_memberships(workspace, rostered_student, utcnow(), [(-24 * 30, None)])
        await client.post(
            "/api/v1/lessons/series",
            json=started_payload
            | {
                "workspaceId": workspace["id"],
                "price": "150.00",
                "currency": "PLN",
                "lessonCount": 5,
            },
        )
        created = await lessons_around_now(client)
        attendance = f"/api/v1/lessons/{created[0]['id']}/attendance"
        await client.put(f"{attendance}/{rostered_student}", json=ABSENT_MARK)
        await client.patch(f"/api/v1/lessons/{created[2]['id']}", json={"title": "Exam"})
        await client.patch(f"/api/v1/lessons/{created[3]['id']}/status", json=CANCELLED)
        before, [series] = await stored(client)
        [balance] = (await client.get("/api/v1/balances")).json()["data"]

        response = await delete_series(client, series["id"], action)

        assert response.status_code == 204
        assert await stored(client) == (standalone(before[:left]), [])
        assert balance["charged"] == "150.00"
        assert (await client.get("/api/v1/balances")).json()["data"] == [balance]
        [participant] = (await client.get(attendance)).json()["data"]
        assert participant.items() >= ABSENT_MARK.items()

    # GIVEN a weekly series
    # WHEN the tutor deletes it and does not say what happens to the lessons, or says it wrong
    # THEN the API answers 400 and names the parameter, and nothing changes
    @pytest.mark.parametrize("params", [{}, {"lessons": "all"}], ids=["missing", "unknown"])
    async def test_requires_a_choice_for_the_lessons(self, client, weekly, params):
        before = await stored(client)

        response = await client.delete(
            f"/api/v1/lessons/series/{weekly[0]['seriesId']}", params=params
        )

        assert response.status_code == 400
        assert [error["field"] for error in response.json()["errors"]] == ["lessons"]
        assert await stored(client) == before


class TestLessonSeriesOfAnotherRequest:
    # GIVEN a weekly series of the tutor
    # WHEN another tutor updates and deletes it and a series that does not exist
    # THEN all answers are the same 404, and the series of the first tutor stays the same
    async def test_hides_another_tutors_series(self, client, weekly, signed_in, another_tutor):
        for series_id in (weekly[0]["seriesId"], str(uuid4())):
            for response in (
                await update_series(client, series_id, {"title": "Taken"}),
                await delete_series(client, series_id, "delete"),
            ):
                assert response.status_code == 404
                assert error_body(response) == {
                    "status": 404,
                    "message": f"Lesson series not found: {series_id}",
                }

        await client.post("/api/v1/auth/login", json=signed_in)
        assert await lessons_from_september(client) == weekly
        assert [series["title"] for series in await all_series(client)] == ["Past simple"]

    # GIVEN a request that adds Thursdays to a series
    # WHEN another one renames the series, or its first lesson and the following ones, and waits
    # THEN the new title is also on the lessons that the first request created
    @pytest.mark.parametrize(
        "rename",
        [
            lambda client, lesson: update_series(client, lesson["seriesId"], {"title": "Exam"}),
            lambda client, lesson: update_following(client, lesson, {"title": "Exam"}),
        ],
        ids=["series", "following"],
    )
    async def test_keeps_both_simultaneous_updates(self, client, weekly, overlap, rename):
        first, second = await overlap(
            lambda: update_series(client, weekly[0]["seriesId"], {"weekdays": ["TU", "TH"]}),
            lambda: rename(client, weekly[0]),
        )

        assert (first.status_code, second.status_code) == (200, 200)
        lessons, [series] = await stored(client)
        assert (series["title"], series["weekdays"]) == ("Exam", ["TU", "TH"])
        assert [lesson["title"] for lesson in lessons] == ["Exam"] * 7

    # GIVEN a request that deletes a series and keeps its lessons, and one that updates the series
    # WHEN the update waits until the series is deleted
    # THEN the update answers 404, and the lessons stay as they were, without a series
    async def test_updates_while_the_series_is_deleted(self, client, weekly, overlap):
        series_id = weekly[0]["seriesId"]

        deleted, updated = await overlap(
            lambda: delete_series(client, series_id, "keep"),
            lambda: update_series(client, series_id, {"title": "Exam"}),
        )

        assert (deleted.status_code, updated.status_code) == (204, 404)
        assert updated.json()["message"] == f"Lesson series not found: {series_id}"
        assert await lessons_from_september(client) == standalone(weekly)
        assert await all_series(client) == []


STUDENT = {"email": "john@lumen.io", "password": "s3cret-password"}
STUDENT_SUMMARY_FIELDS = {
    "id",
    "workspaceId",
    "title",
    "scheduledStart",
    "durationMinutes",
    "status",
    "meetingUrl",
    "tutor",
    "attendance",
    "pays",
}
STUDENT_DETAIL_FIELDS = STUDENT_SUMMARY_FIELDS | {
    "tutorId",
    "seriesId",
    "isSeriesException",
    "description",
    "chargeable",
    "createdAt",
    "updatedAt",
}


class TestStudentLessons:
    @pytest.fixture
    def start(self) -> datetime:
        return utcnow() - timedelta(days=3)

    @pytest.fixture
    async def classmate(self, client, signed_in, add_to_roster) -> str:
        jane = {"email": "jane@lumen.io", "password": "s3cret-password"}
        await client.post(
            "/api/v1/auth/register", json=jane | {"fullName": "Jane Roe", "role": "STUDENT"}
        )
        return await add_to_roster(jane)

    @pytest.fixture
    async def priced_workspace(self, client, signed_in) -> dict:
        response = await client.post(
            "/api/v1/workspaces", json={"name": "Math", "lessonPrice": "90.00", "currency": "PLN"}
        )
        return response.json()["data"]

    @pytest.fixture
    async def taught(self, client, priced_workspace, rostered_student, classmate, start) -> dict:
        for member in (rostered_student, classmate):
            await store_memberships(priced_workspace, member, start, [(-24, None)])
        lesson = (
            await client.post(
                "/api/v1/lessons",
                json={
                    "workspaceId": priced_workspace["id"],
                    "title": "Fractions",
                    "description": "Bring the workbook",
                    "meetingUrl": "https://meet.google.com/abc-mnop-xyz",
                    "scheduledStart": start.isoformat(),
                    "durationMinutes": 60,
                },
            )
        ).json()["data"]
        await client.put(f"/api/v1/lessons/{lesson['id']}/attendance/{classmate}", json=ABSENT_MARK)
        return lesson

    @pytest.fixture
    async def other_tutor(self, client, taught) -> dict[str, str]:
        eve = {"email": "eve@lumen.io", "password": "s3cret-password"}
        await client.post(
            "/api/v1/auth/register", json=eve | {"fullName": "Eve Curie", "role": "TUTOR"}
        )
        response = await client.post("/api/v1/auth/login", json=eve)
        return {"Authorization": f"Bearer {response.cookies['access_token']}"}

    def window(self, start: datetime) -> dict[str, str]:
        return {
            "from": (start - timedelta(days=1)).isoformat(),
            "to": (start + timedelta(days=7)).isoformat(),
        }

    # GIVEN a priced lesson of a class with the student and a classmate marked absent
    # WHEN the student lists the lessons and opens the lesson
    # THEN both answers have the tutor, the own attendance and payment, but no price or other marks
    async def test_shows_a_member_the_lesson_without_a_price_or_other_marks(
        self, client, taught, classmate, priced_workspace, start
    ):
        tutor_id = (await client.get("/api/v1/users/me")).json()["data"]["id"]
        await client.post("/api/v1/auth/login", json=STUDENT)

        listed = await client.get("/api/v1/lessons", params=self.window(start))
        opened = await client.get(f"/api/v1/lessons/{taught['id']}")

        assert (listed.status_code, opened.status_code) == (200, 200)
        [summary] = listed.json()["data"]
        detail = opened.json()["data"]
        assert set(summary) == STUDENT_SUMMARY_FIELDS
        assert set(detail) == STUDENT_DETAIL_FIELDS
        for body in (summary, detail):
            assert body["id"] == taught["id"]
            assert body["workspaceId"] == priced_workspace["id"]
            assert body["meetingUrl"] == "https://meet.google.com/abc-mnop-xyz"
            assert body["status"] == "COMPLETED"
            assert body["tutor"] == {"id": tutor_id, "fullName": "Ada Lovelace"}
            assert (body["attendance"], body["pays"]) == ("ATTENDED", True)
        assert detail["description"] == "Bring the workbook"
        for response in (listed, opened):
            assert "price" not in response.text
            assert "currency" not in response.text
            assert "90.00" not in response.text
            assert "ABSENT" not in response.text
            assert classmate not in response.text

    # GIVEN priced lessons of the class in every state that decides a charge, one completed early
    # WHEN the student lists the lessons and the tutor opens the balance of the student
    # THEN the balance charges exactly the lessons the student is told to pay for
    async def test_pays_matches_the_charges_of_the_balance(
        self, client, priced_workspace, rostered_student, start
    ):
        await store_memberships(priced_workspace, rostered_student, start, [(-24, None)])
        now = utcnow()
        table = {
            "completed": (start, None, None),
            "completed early": (now + timedelta(days=40), {"status": "COMPLETED"}, None),
            "scheduled": (now + timedelta(days=2), None, None),
            "cancelled with payment": (
                start + timedelta(hours=2),
                {"status": "CANCELLED", "chargeable": True},
                None,
            ),
            "planned and cancelled with payment": (
                now + timedelta(days=3),
                {"status": "CANCELLED", "chargeable": True},
                None,
            ),
            "cancelled without payment": (
                start + timedelta(hours=4),
                {"status": "CANCELLED", "chargeable": False},
                None,
            ),
            "charged absence": (
                start + timedelta(hours=6),
                None,
                ABSENT_MARK | {"chargeable": True},
            ),
            "excused absence": (start + timedelta(hours=8), None, ABSENT_MARK),
        }
        ids = {}
        for name, (at, status, absence) in table.items():
            lesson = (
                await client.post(
                    "/api/v1/lessons",
                    json={
                        "workspaceId": priced_workspace["id"],
                        "scheduledStart": at.isoformat(),
                        "durationMinutes": 60,
                    },
                )
            ).json()["data"]
            ids[lesson["id"]] = name
            if status:
                await client.patch(f"/api/v1/lessons/{lesson['id']}/status", json=status)
            if absence:
                await client.put(
                    f"/api/v1/lessons/{lesson['id']}/attendance/{rostered_student}", json=absence
                )
        balances = (await client.get("/api/v1/balances")).json()["data"]
        await client.post("/api/v1/auth/login", json=STUDENT)

        listed = (
            await client.get(
                "/api/v1/lessons",
                params={
                    "from": (start - timedelta(days=1)).isoformat(),
                    "to": (now + timedelta(days=41)).isoformat(),
                },
            )
        ).json()["data"]

        paid_for = {ids[lesson["id"]] for lesson in listed if lesson["pays"] is True}
        assert paid_for == {
            "completed",
            "completed early",
            "cancelled with payment",
            "planned and cancelled with payment",
            "charged absence",
        }
        [balance] = balances
        assert balance["tutorStudentId"] == rostered_student
        assert balance["charged"] == f"{90 * len(paid_for)}.00"

    # GIVEN a lesson that the student missed with an excuse from payment
    # WHEN the student opens it
    # THEN it is marked absent and is not charged
    async def test_shows_the_own_absence(self, client, taught, rostered_student):
        await client.put(
            f"/api/v1/lessons/{taught['id']}/attendance/{rostered_student}", json=ABSENT_MARK
        )
        await client.post("/api/v1/auth/login", json=STUDENT)

        body = (await client.get(f"/api/v1/lessons/{taught['id']}")).json()["data"]

        assert (body["attendance"], body["pays"]) == ("ABSENT", False)

    # GIVEN classes of two tutors with the student and a lesson in each
    # WHEN the student lists the lessons
    # THEN both lessons are returned, each with its own tutor
    async def test_lists_the_lessons_of_every_tutor(
        self, client, taught, other_tutor, add_to_roster, start
    ):
        workspace = (
            await client.post("/api/v1/workspaces", json={"name": "Physics"}, headers=other_tutor)
        ).json()["data"]
        entry = await add_to_roster(STUDENT, other_tutor)
        await store_memberships(workspace, entry, start, [(-24, None)])
        await client.post(
            "/api/v1/lessons",
            json={
                "workspaceId": workspace["id"],
                "scheduledStart": (start + timedelta(days=1)).isoformat(),
                "durationMinutes": 60,
            },
            headers=other_tutor,
        )
        await client.post("/api/v1/auth/login", json=STUDENT)

        body = (await client.get("/api/v1/lessons", params=self.window(start))).json()["data"]

        assert [lesson["tutor"]["fullName"] for lesson in body] == ["Ada Lovelace", "Eve Curie"]
        assert [lesson["pays"] for lesson in body] == [True, False]

    # GIVEN a lesson of the class, a lesson without a class and a lesson of another class
    # WHEN the student lists the lessons, also filtered by the other class, and opens each
    # THEN only the lesson of the own class is listed and opened, and the others answer 404
    async def test_hides_the_lessons_out_of_reach(self, client, taught, payload, start):
        other = (await client.post("/api/v1/workspaces", json={"name": "Physics"})).json()["data"]
        hidden = [
            (
                await client.post(
                    "/api/v1/lessons",
                    json=payload
                    | {"scheduledStart": (start + timedelta(days=day)).isoformat()}
                    | extra,
                )
            ).json()["data"]["id"]
            for day, extra in ((1, {}), (2, {"workspaceId": other["id"]}))
        ]
        await client.post("/api/v1/auth/login", json=STUDENT)
        window = self.window(start)

        listed = (await client.get("/api/v1/lessons", params=window)).json()["data"]
        filtered = await client.get("/api/v1/lessons", params=window | {"workspaceId": other["id"]})

        assert [lesson["id"] for lesson in listed] == [taught["id"]]
        assert (filtered.status_code, filtered.json()["data"]) == (200, [])
        for lesson_id in (*hidden, str(uuid4())):
            response = await client.get(f"/api/v1/lessons/{lesson_id}")
            assert error_body(response) == {
                "status": 404,
                "message": f"Lesson not found: {lesson_id}",
            }

    # GIVEN a lesson of a class that the student was removed from
    # WHEN the student lists the lessons and opens the lesson
    # THEN the list is empty, and the lesson answers 404
    async def test_hides_the_lessons_of_a_workspace_the_student_left(
        self, client, taught, priced_workspace, rostered_student, start
    ):
        await client.delete(
            f"/api/v1/workspaces/{priced_workspace['id']}/students/{rostered_student}"
        )
        await client.post("/api/v1/auth/login", json=STUDENT)

        listed = await client.get("/api/v1/lessons", params=self.window(start))
        opened = await client.get(f"/api/v1/lessons/{taught['id']}")

        assert (listed.status_code, listed.json()["data"]) == (200, [])
        assert opened.status_code == 404

    # GIVEN a lesson of an archived class that the student is in
    # WHEN the student lists the lessons and opens the lesson
    # THEN the lesson is listed and opened
    async def test_shows_the_lessons_of_an_archived_workspace(
        self, client, taught, priced_workspace, start
    ):
        await client.patch(f"/api/v1/workspaces/{priced_workspace['id']}/archive")
        await client.post("/api/v1/auth/login", json=STUDENT)

        listed = await client.get("/api/v1/lessons", params=self.window(start))
        opened = await client.get(f"/api/v1/lessons/{taught['id']}")

        assert [lesson["id"] for lesson in listed.json()["data"]] == [taught["id"]]
        assert (opened.status_code, opened.json()["data"]["id"]) == (200, taught["id"])

    # GIVEN a member of a class
    # WHEN the student lists the lessons of a range that is too wide
    # THEN the API answers 400
    async def test_keeps_the_range_rules_for_a_student(self, client, taught, start):
        await client.post("/api/v1/auth/login", json=STUDENT)

        response = await client.get(
            "/api/v1/lessons",
            params={"from": start.isoformat(), "to": (start + timedelta(days=63)).isoformat()},
        )

        assert response.status_code == 400

    # GIVEN a member of the class of a lesson
    # WHEN the student calls every lesson route that only a tutor may use
    # THEN the API answers 403 each time
    async def test_refuses_a_student_on_the_tutor_routes(
        self, client, taught, rostered_student, payload
    ):
        await client.post("/api/v1/auth/login", json=STUDENT)
        base = f"/api/v1/lessons/{taught['id']}"
        table = [
            ("POST", "/api/v1/lessons", payload),
            ("POST", "/api/v1/lessons/meetings", {"platform": "GOOGLE_MEET"}),
            ("PATCH", base, {"title": "Taken"}),
            ("DELETE", base, None),
            ("PATCH", f"{base}/status", {"status": "COMPLETED"}),
            ("GET", f"{base}/attendance", None),
            ("PUT", f"{base}/attendance/{rostered_student}", ABSENT_MARK),
            ("DELETE", f"{base}/attendance/{rostered_student}", None),
        ]

        answered = {
            f"{method} {path}": (await client.request(method, path, json=body)).status_code
            for method, path, body in table
        }

        assert answered == dict.fromkeys(answered, 403)
