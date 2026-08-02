from dataclasses import dataclass

import phonenumbers


@dataclass(frozen=True, slots=True)
class PhoneNumber:
    """Phone number stored in E.164 form.

    Parsed without a default region, so the input has to carry its country
    code. Unlike the Java record this one never holds an empty value: absence
    is expressed as `PhoneNumber | None` at the call site.
    """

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
