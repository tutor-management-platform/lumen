from typing import Annotated

from pydantic import BeforeValidator, EmailStr


def _normalise(value: object) -> object:
    return value.strip().lower() if isinstance(value, str) else value


Email = Annotated[EmailStr, BeforeValidator(_normalise)]
