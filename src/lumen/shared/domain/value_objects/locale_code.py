import re
from dataclasses import dataclass

# BCP 47 shape: a language subtag optionally followed by script/region subtags.
_PATTERN = re.compile(r"^[a-zA-Z]{2,8}(-[a-zA-Z0-9]{1,8})*$")


@dataclass(frozen=True, slots=True)
class LocaleCode:
    """Language tag, for example `en` or `en-US`."""

    value: str

    def __post_init__(self) -> None:
        if not _PATTERN.match(self.value):
            raise ValueError(f"Invalid locale: {self.value}")

    @property
    def language(self) -> str:
        return self.value.split("-")[0].lower()

    def __str__(self) -> str:
        return self.value
