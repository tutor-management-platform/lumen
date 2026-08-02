import pytest

from lumen.core.schemas.base import BaseSchema
from lumen.core.schemas.pagination import DEFAULT_SIZE, MAX_SIZE, PageRequest, PageResponse


class Sample(BaseSchema):
    full_name: str
    avatar_url: str | None = None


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


class TestPageRequest:
    def test_defaults_match_the_java_controller(self):
        page_request = PageRequest()

        assert page_request.page == 0
        assert page_request.size == DEFAULT_SIZE

    @pytest.mark.parametrize(("given", "expected"), [(-1, 0), (-100, 0), (0, 0), (3, 3)])
    def test_negative_page_is_clamped_to_zero(self, given, expected):
        assert PageRequest(page=given).page == expected

    @pytest.mark.parametrize(
        ("given", "expected"),
        [(0, DEFAULT_SIZE), (-5, DEFAULT_SIZE), (1, 1), (100, 100), (101, MAX_SIZE)],
    )
    def test_size_is_clamped_into_range(self, given, expected):
        assert PageRequest(size=given).size == expected

    def test_offset_is_page_times_size(self):
        assert PageRequest(page=3, size=25).offset == 75

    def test_limit_is_size(self):
        assert PageRequest(page=3, size=25).limit == 25

    def test_offset_of_first_page_is_zero(self):
        assert PageRequest(page=0, size=20).offset == 0


class TestPageResponse:
    def test_serialises_totals_as_camel_case(self):
        response = PageResponse.of(["a"], PageRequest(page=0, size=20), total_elements=1)

        assert response.model_dump(by_alias=True) == {
            "content": ["a"],
            "page": 0,
            "size": 20,
            "totalElements": 1,
            "totalPages": 1,
        }

    @pytest.mark.parametrize(
        ("total", "size", "expected_pages"),
        [(0, 20, 0), (1, 20, 1), (20, 20, 1), (21, 20, 2), (100, 20, 5), (101, 20, 6)],
    )
    def test_total_pages_rounds_up(self, total, size, expected_pages):
        response = PageResponse.of([], PageRequest(size=size), total_elements=total)

        assert response.total_pages == expected_pages

    def test_carries_the_requested_page_and_size(self):
        response = PageResponse.of([], PageRequest(page=2, size=15), total_elements=100)

        assert (response.page, response.size) == (2, 15)
