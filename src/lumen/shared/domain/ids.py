from typing import NewType
from uuid import UUID

UserId = NewType("UserId", UUID)
OAuthConnectionId = NewType("OAuthConnectionId", UUID)
WorkspaceId = NewType("WorkspaceId", UUID)
WorkspaceMembershipId = NewType("WorkspaceMembershipId", UUID)
TutorStudentId = NewType("TutorStudentId", UUID)

TutorId = NewType("TutorId", UserId)
StudentId = NewType("StudentId", UserId)
