from lumen.shared.pagination import PageRequest


def test_offset_and_limit_follow_page_and_size():
    page_request = PageRequest(page=3, size=25)

    assert (page_request.offset, page_request.limit) == (75, 25)
