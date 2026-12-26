from starlette.requests import Request

from lumen.core.ratelimit.deps import get_client_ip


def build_request(client: tuple[str, int] | None) -> Request:
    return Request({"type": "http", "client": client, "headers": []})


# GIVEN a request from a known address
# WHEN the address of the client is read
# THEN it is the address of the connection
def test_reads_the_peer_address():
    assert get_client_ip(build_request(("203.0.113.7", 5000))) == "203.0.113.7"


# GIVEN a request without an address
# WHEN the address of the client is read
# THEN it is "unknown"
def test_falls_back_when_the_peer_is_unknown():
    assert get_client_ip(build_request(None)) == "unknown"
