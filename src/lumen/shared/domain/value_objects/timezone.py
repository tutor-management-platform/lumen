from dataclasses import dataclass
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError


@dataclass(frozen=True, slots=True)
class Timezone:
    """IANA timezone name, for example `Europe/Warsaw`."""

    value: str

    def __post_init__(self) -> None:
        try:
            ZoneInfo(self.value)
        except (ZoneInfoNotFoundError, ValueError) as error:
            raise ValueError(f"Invalid timezone: {self.value}") from error

    def to_zoneinfo(self) -> ZoneInfo:
        return ZoneInfo(self.value)

    def __str__(self) -> str:
        return self.value
