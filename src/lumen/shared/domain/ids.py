"""Typed identifiers.

Every entity gets its own identifier type instead of a bare UUID, so passing a
workspace id where a user id is expected is a type error. `NewType` gives that
check without a wrapper object: at runtime these *are* UUIDs, so they go
straight into SQLAlchemy columns, Pydantic schemas and f-strings with nothing
to unwrap.

    user_id = UserId(uuid4())      # explicit, checked
    workspace_id = WorkspaceId(id) # never accepted as a UserId

Role identifiers are built on top of `UserId` because a tutor *is* a user: a
`TutorId` can be passed wherever a `UserId` is wanted, while the reverse needs
the explicit `TutorId(user_id)` that marks where the role is asserted.
"""

from typing import NewType
from uuid import UUID

UserId = NewType("UserId", UUID)
WorkspaceId = NewType("WorkspaceId", UUID)
WorkspaceMembershipId = NewType("WorkspaceMembershipId", UUID)
TutorStudentId = NewType("TutorStudentId", UUID)

TutorId = NewType("TutorId", UserId)
StudentId = NewType("StudentId", UserId)
