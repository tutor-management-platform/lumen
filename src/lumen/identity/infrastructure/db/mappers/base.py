from typing import Any

from pydantic import BaseModel

from lumen.core.db.base import Base


class BaseMapper[DomainT: BaseModel, ModelT: Base]:
    def __init__(self, domain_type: type[DomainT], model_type: type[ModelT]) -> None:
        self._domain_type = domain_type
        self._model_type = model_type

    def to_domain(self, model: ModelT) -> DomainT:
        return self._domain_type.model_validate(model, from_attributes=True)

    def to_columns(self, entity: DomainT) -> dict[str, Any]:
        return entity.model_dump()
