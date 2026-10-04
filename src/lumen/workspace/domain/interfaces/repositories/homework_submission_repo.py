from abc import ABC, abstractmethod

from lumen.shared.domain.ids import HomeworkId, UserId
from lumen.workspace.domain.entities import HomeworkSubmission


class HomeworkSubmissionRepository(ABC):
    @abstractmethod
    async def get(
        self, homework_id: HomeworkId, student_id: UserId
    ) -> HomeworkSubmission | None: ...

    @abstractmethod
    async def create(self, submission: HomeworkSubmission) -> None: ...

    @abstractmethod
    async def update(self, submission: HomeworkSubmission) -> None: ...
