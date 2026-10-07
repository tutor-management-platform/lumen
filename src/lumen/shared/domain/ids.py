from typing import NewType
from uuid import UUID

UserId = NewType("UserId", UUID)
OAuthConnectionId = NewType("OAuthConnectionId", UUID)
WorkspaceId = NewType("WorkspaceId", UUID)
WorkspaceMembershipId = NewType("WorkspaceMembershipId", UUID)
TutorStudentId = NewType("TutorStudentId", UUID)
HomeworkId = NewType("HomeworkId", UUID)
HomeworkAttachmentId = NewType("HomeworkAttachmentId", UUID)
LessonId = NewType("LessonId", UUID)
MaterialId = NewType("MaterialId", UUID)
MaterialCategoryId = NewType("MaterialCategoryId", UUID)
