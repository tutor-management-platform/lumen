from copy import deepcopy
from datetime import UTC, datetime
from typing import Any

from fastapi.responses import JSONResponse

from lumen.core.schemas.base import BaseSchema, UtcTimestamp


class SuccessResponse(BaseSchema):
    status: int
    timestamp: UtcTimestamp
    data: Any


class EnvelopeResponse(JSONResponse):
    def render(self, content: object) -> bytes:
        body = SuccessResponse(status=self.status_code, timestamp=datetime.now(UTC), data=content)
        return body.model_dump_json().encode()


def enveloped(openapi: dict[str, Any], prefix: str) -> dict[str, Any]:
    document = deepcopy(openapi)
    for path, operations in document["paths"].items():
        if path.startswith(prefix):
            for operation in operations.values():
                _wrap_success_schemas(operation["responses"])
    return document


def _wrap_success_schemas(responses: dict[str, Any]) -> None:
    envelope = SuccessResponse.model_json_schema(mode="serialization")
    for status, response in responses.items():
        media = response.get("content", {}).get("application/json")
        if status.startswith("2") and media and media["schema"]:
            properties = {**envelope["properties"], "data": media["schema"]}
            media["schema"] = {**envelope, "properties": properties}
