from typing import Annotated

from pydantic_extra_types.phone_numbers import PhoneNumberValidator

PhoneNumber = Annotated[str, PhoneNumberValidator(number_format="E164")]
