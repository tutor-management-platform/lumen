from datetime import UTC, datetime, timedelta, timezone

from lumen.core.schemas.base import BaseSchema, UtcTimestamp


class Sample(BaseSchema):
    full_name: str
    photo_url: str | None = None


class Stamped(BaseSchema):
    happened_at: UtcTimestamp


class TestBaseSchema:
    # GIVEN a schema with snake case fields
    # WHEN it is serialised
    # THEN the names of the fields are in camel case
    def test_serialises_field_names_as_camel_case(self):
        dumped = Sample(full_name="Ada Lovelace").model_dump(by_alias=True)

        assert dumped == {"fullName": "Ada Lovelace", "photoUrl": None}

    # GIVEN input with camel case names
    # WHEN a schema is built from it
    # THEN the fields are filled
    def test_accepts_camel_case_input(self):
        assert Sample.model_validate({"fullName": "Ada"}).full_name == "Ada"

    # GIVEN input with snake case names
    # WHEN a schema is built from it
    # THEN the fields are filled
    def test_accepts_snake_case_input(self):
        assert Sample.model_validate({"full_name": "Ada"}).full_name == "Ada"


class TestUtcTimestamp:
    # GIVEN a time with the offset of Warsaw
    # WHEN it is serialised
    # THEN it is converted to UTC and ends with Z
    def test_converts_another_offset_to_utc(self):
        warsaw = timezone(timedelta(hours=2))
        stamped = Stamped(happened_at=datetime(2026, 8, 2, 14, 30, tzinfo=warsaw))

        assert stamped.model_dump(by_alias=True)["happenedAt"] == "2026-08-02T12:30:00Z"

    # GIVEN a time with microseconds
    # WHEN it is serialised
    # THEN the microseconds are kept
    def test_keeps_microseconds(self):
        stamped = Stamped(happened_at=datetime(2026, 8, 2, 12, 30, 0, 123456, tzinfo=UTC))

        assert stamped.model_dump(by_alias=True)["happenedAt"] == "2026-08-02T12:30:00.123456Z"
