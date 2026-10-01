from fastapi import Request


def get_client_ip(request: Request) -> str:
    return request.client.host if request.client else "unknown"
