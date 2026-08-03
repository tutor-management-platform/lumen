from datetime import UTC, datetime, timedelta, timezone

from lumen.core.schemas.base import BaseSchema, UtcTimestamp


class Sample(BaseSchema):
    full_name: str
    avatar_url: str | None = None


class Stamped(BaseSchema):
    happened_at: UtcTimestamp


class TestBaseSchema:
    def test_serialises_field_names_as_camel_case(self):
        dumped = Sample(full_name="Ada Lovelace").model_dump(by_alias=True)

        assert dumped == {"fullName": "Ada Lovelace", "avatarUrl": None}

    def test_accepts_camel_case_input(self):
        assert Sample.model_validate({"fullName": "Ada"}).full_name == "Ada"

    def test_accepts_snake_case_input(self):
        assert Sample.model_validate({"full_name": "Ada"}).full_name == "Ada"

    def test_single_word_fields_are_unchanged(self):
        class Single(BaseSchema):
            status: str

        assert Single(status="ACTIVE").model_dump(by_alias=True) == {"status": "ACTIVE"}


class TestUtcTimestamp:
    def test_ends_with_a_z_rather_than_an_offset(self):
        stamped = Stamped(happened_at=datetime(2026, 8, 2, 12, 30, tzinfo=UTC))

        assert stamped.model_dump(by_alias=True)["happenedAt"] == "2026-08-02T12:30:00Z"

    def test_converts_another_offset_to_utc(self):
        warsaw = timezone(timedelta(hours=2))
        stamped = Stamped(happened_at=datetime(2026, 8, 2, 14, 30, tzinfo=warsaw))

        assert stamped.model_dump(by_alias=True)["happenedAt"] == "2026-08-02T12:30:00Z"

    def test_keeps_microseconds(self):
        stamped = Stamped(happened_at=datetime(2026, 8, 2, 12, 30, 0, 123456, tzinfo=UTC))

        assert stamped.model_dump(by_alias=True)["happenedAt"] == "2026-08-02T12:30:00.123456Z"
