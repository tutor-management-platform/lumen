from pydantic import BaseModel, ConfigDict
from pydantic.alias_generators import to_camel


class BaseSchema(BaseModel):
    """Base for every request and response schema.

    Fields are written in snake_case and exposed as camelCase, which is what
    the Java backend produced and what the frontend already consumes. Input is
    accepted under either spelling.
    """

    model_config = ConfigDict(
        alias_generator=to_camel,
        populate_by_name=True,
        from_attributes=True,
    )
