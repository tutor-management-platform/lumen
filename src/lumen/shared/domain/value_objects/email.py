from typing import Annotated

from pydantic import AfterValidator, BeforeValidator, EmailStr


def _strip(value: str) -> str:
    return value.strip() if isinstance(value, str) else value


Email = Annotated[EmailStr, BeforeValidator(_strip), AfterValidator(str.lower)]
