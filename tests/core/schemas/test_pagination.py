import pytest

from lumen.core.schemas.pagination import PageResponse
from lumen.shared.pagination import PageRequest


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
        response = PageResponse.of([], PageRequest(page=0, size=20), total_elements=total)

        assert response.total_pages == expected_pages
