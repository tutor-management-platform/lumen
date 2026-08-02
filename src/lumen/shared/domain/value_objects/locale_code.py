from typing import Annotated

from pydantic import StringConstraints

LocaleCode = Annotated[str, StringConstraints(pattern=r"^[a-zA-Z]{2,8}(-[a-zA-Z0-9]{1,8})*$")]
