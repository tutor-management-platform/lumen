import re
from dataclasses import dataclass

_PATTERN = re.compile(r"^[a-zA-Z]{2,8}(-[a-zA-Z0-9]{1,8})*$")


@dataclass(frozen=True, slots=True)
class LocaleCode:
    value: str

    def __post_init__(self) -> None:
        if not _PATTERN.match(self.value):
            raise ValueError(f"Invalid locale: {self.value}")

    @property
    def language(self) -> str:
        return self.value.split("-")[0].lower()

    def __str__(self) -> str:
        return self.value
