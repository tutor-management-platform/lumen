import pytest

from lumen.core.schemas.pagination import DEFAULT_SIZE, MAX_SIZE, PageRequest, PageResponse


class TestPageRequest:
    @pytest.mark.parametrize(
        ("given", "expected"), [(-1, 0), (0, 0), (3, 3)], ids=["negative", "first", "later"]
    )
    def test_negative_page_is_clamped_to_zero(self, given, expected):
        assert PageRequest(page=given).page == expected

    @pytest.mark.parametrize(
        ("given", "expected"),
        [(0, DEFAULT_SIZE), (-5, DEFAULT_SIZE), (1, 1), (100, 100), (101, MAX_SIZE)],
        ids=["zero", "negative", "smallest", "largest", "too-large"],
    )
    def test_size_is_clamped_into_range(self, given, expected):
        assert PageRequest(size=given).size == expected

    def test_offset_and_limit_follow_page_and_size(self):
        page_request = PageRequest(page=3, size=25)

        assert (page_request.offset, page_request.limit) == (75, 25)


class TestPageResponse:
    def test_serialises_totals_as_camel_case(self):
        response = PageResponse.of(["a"], PageRequest(page=2, size=20), total_elements=41)

        assert response.model_dump(by_alias=True) == {
            "content": ["a"],
            "page": 2,
            "size": 20,
            "totalElements": 41,
            "totalPages": 3,
        }

    @pytest.mark.parametrize(
        ("total", "expected_pages"),
        [(0, 0), (1, 1), (20, 1), (21, 2)],
        ids=["empty", "one", "exactly-full", "one-over"],
    )
    def test_total_pages_rounds_up(self, total, expected_pages):
        response = PageResponse.of([], PageRequest(size=20), total_elements=total)

        assert response.total_pages == expected_pages
