from abc import ABC, abstractmethod
from typing import Any


class UseCase(ABC):
    @abstractmethod
    async def execute(self, *args: Any, **kwargs: Any) -> Any:  # noqa: ANN401
        ...
