from lumen.shared.pagination import PageRequest


# GIVEN a page number and a page size
# WHEN the offset and the limit are read
# THEN the offset skips the pages before, and the limit is the page size
def test_offset_and_limit_follow_page_and_size():
    page_request = PageRequest(page=3, size=25)

    assert (page_request.offset, page_request.limit) == (75, 25)
