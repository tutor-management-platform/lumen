from dataclasses import dataclass

import phonenumbers


@dataclass(frozen=True, slots=True)
class PhoneNumber:
    value: str

    def __post_init__(self) -> None:
        try:
            parsed = phonenumbers.parse(self.value, None)
        except phonenumbers.NumberParseException as error:
            raise ValueError(f"Invalid phone number: {self.value}") from error

        if not phonenumbers.is_valid_number(parsed):
            raise ValueError(f"Invalid phone number: {self.value}")

        formatted = phonenumbers.format_number(parsed, phonenumbers.PhoneNumberFormat.E164)
        object.__setattr__(self, "value", formatted)

    def __str__(self) -> str:
        return self.value
