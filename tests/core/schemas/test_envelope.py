from datetime import datetime

import httpx
import pytest
from fastapi import APIRouter, FastAPI, Response

from lumen.core.schemas.base import BaseSchema
from lumen.core.schemas.envelope import EnvelopeResponse, enveloped


class Item(BaseSchema):
    file_name: str
    note: str | None = None


def build_app() -> FastAPI:
    app = FastAPI()
    router = APIRouter(prefix="/api/v1", default_response_class=EnvelopeResponse)

    @router.get("/item")
    async def item() -> Item:
        return Item(file_name="plan.pdf")

    @router.get("/compact", response_model_exclude_none=True)
    async def compact() -> Item:
        return Item(file_name="plan.pdf")

    @router.post("/items", status_code=201)
    async def items() -> list[Item]:
        return [Item(file_name="plan.pdf")]

    @router.get("/nothing")
    async def nothing() -> Item | None:
        return None

    @router.delete("/item", status_code=204)
    async def delete() -> None:
        return None

    @router.post("/accepted", status_code=202)
    async def accepted() -> Response:
        return Response(status_code=202)

    @app.get("/health")
    async def health() -> dict[str, str]:
        return {"status": "UP"}

    app.include_router(router)
    return app


@pytest.fixture
def client() -> httpx.AsyncClient:
    return httpx.AsyncClient(transport=httpx.ASGITransport(app=build_app()), base_url="http://test")


class TestBody:
    # GIVEN a route that returns an object
    # WHEN it is requested
    # THEN the body has exactly the status, the timestamp and the object with camel case names
    async def test_wraps_an_object(self, client):
        async with client:
            response = await client.get("/api/v1/item")

        body = response.json()
        assert set(body) == {"status", "timestamp", "data"}
        assert body["status"] == 200
        assert body["data"] == {"fileName": "plan.pdf", "note": None}

    # GIVEN a route that returns a list with the status 201
    # WHEN it is requested
    # THEN the list is in the data, and the status in the body is the one of the response
    async def test_wraps_a_list_and_repeats_the_status(self, client):
        async with client:
            response = await client.post("/api/v1/items")

        assert response.status_code == 201
        assert response.json()["status"] == 201
        assert response.json()["data"] == [{"fileName": "plan.pdf", "note": None}]

    # GIVEN a route that has nothing to return
    # WHEN it is requested
    # THEN the data is null and is not left out
    async def test_keeps_null_data(self, client):
        async with client:
            response = await client.get("/api/v1/nothing")

        assert response.json()["data"] is None

    # GIVEN a route that leaves out empty fields
    # WHEN it is requested
    # THEN the empty fields are left out of the data as before
    async def test_does_not_change_how_the_data_is_serialized(self, client):
        async with client:
            response = await client.get("/api/v1/compact")

        assert response.json()["data"] == {"fileName": "plan.pdf"}

    # GIVEN a route that returns an object
    # WHEN it is requested
    # THEN the timestamp is in UTC and ends with Z
    async def test_timestamp_is_utc_with_a_trailing_z(self, client):
        async with client:
            response = await client.get("/api/v1/item")

        timestamp = response.json()["timestamp"]
        assert timestamp.endswith("Z")
        assert datetime.fromisoformat(timestamp).tzinfo is not None


class TestWithoutAJsonBody:
    # GIVEN a route with the status 204 and a route that answers with an empty response
    # WHEN they are requested
    # THEN the body stays empty
    @pytest.mark.parametrize(
        ("method", "path", "status"),
        [("DELETE", "/api/v1/item", 204), ("POST", "/api/v1/accepted", 202)],
    )
    async def test_stays_empty(self, client, method, path, status):
        async with client:
            response = await client.request(method, path)

        assert response.status_code == status
        assert response.content == b""

    # GIVEN a route that is not on the router with the envelope
    # WHEN it is requested
    # THEN its body is returned as it is
    async def test_other_routes_are_not_wrapped(self, client):
        async with client:
            response = await client.get("/health")

        assert response.json() == {"status": "UP"}


class TestOpenapi:
    # GIVEN the schema of a route that returns an object
    # WHEN the envelope is added to the document
    # THEN the schema has the status, the timestamp and the object, all required
    def test_describes_the_envelope(self):
        document = enveloped(build_app().openapi(), "/api/v1")

        schema = response_schema(document, "/api/v1/item", "get", "200")
        assert schema["properties"]["status"]["type"] == "integer"
        assert schema["properties"]["timestamp"]["type"] == "string"
        assert schema["properties"]["data"] == {"$ref": "#/components/schemas/Item"}
        assert set(schema["required"]) == {"status", "timestamp", "data"}

    # GIVEN a route outside the prefix and a route that answers with an empty response
    # WHEN the envelope is added to the document
    # THEN their schemas do not change
    def test_leaves_other_responses_alone(self):
        original = build_app().openapi()

        document = enveloped(original, "/api/v1")

        assert document["paths"]["/health"] == original["paths"]["/health"]
        assert document["paths"]["/api/v1/accepted"] == original["paths"]["/api/v1/accepted"]

    # GIVEN a document that the framework keeps for the next request
    # WHEN the envelope is added to it twice
    # THEN both results are the same, so the envelope is never put into another one
    def test_does_not_change_the_original_document(self):
        original = build_app().openapi()

        assert enveloped(original, "/api/v1") == enveloped(original, "/api/v1")


def response_schema(document, path: str, method: str, status: str):
    response = document["paths"][path][method]["responses"][status]
    return response["content"]["application/json"]["schema"]
