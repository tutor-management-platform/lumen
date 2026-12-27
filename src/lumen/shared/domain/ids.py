from typing import NewType
from uuid import UUID

UserId = NewType("UserId", UUID)
OAuthConnectionId = NewType("OAuthConnectionId", UUID)
WorkspaceId = NewType("WorkspaceId", UUID)
WorkspaceMembershipId = NewType("WorkspaceMembershipId", UUID)
TutorStudentId = NewType("TutorStudentId", UUID)
HomeworkId = NewType("HomeworkId", UUID)
HomeworkAttachmentId = NewType("HomeworkAttachmentId", UUID)
HomeworkSubmissionId = NewType("HomeworkSubmissionId", UUID)
SubmissionAttachmentId = NewType("SubmissionAttachmentId", UUID)
LessonId = NewType("LessonId", UUID)
LessonSeriesId = NewType("LessonSeriesId", UUID)
MaterialId = NewType("MaterialId", UUID)
MaterialCategoryId = NewType("MaterialCategoryId", UUID)
PaymentId = NewType("PaymentId", UUID)
StudentInvitationId = NewType("StudentInvitationId", UUID)
