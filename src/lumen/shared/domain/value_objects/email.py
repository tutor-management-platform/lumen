import re
from dataclasses import dataclass

_PATTERN = re.compile(r"^[\w.+-]+@[\w.-]+\.[a-zA-Z]{2,}$")


@dataclass(frozen=True, slots=True)
class Email:
    value: str

    def __post_init__(self) -> None:
        normalised = self.value.strip().lower()
        if not _PATTERN.match(normalised):
            raise ValueError(f"Invalid email: {normalised}")
        object.__setattr__(self, "value", normalised)

    def __str__(self) -> str:
        return self.value
