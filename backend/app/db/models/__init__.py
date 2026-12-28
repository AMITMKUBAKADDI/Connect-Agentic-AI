"""SQLAlchemy 2.x model exports for Phase 1 core schema."""

from app.db.models.agent import (
    AgentConversation,
    AgentMessage,
    AgentPendingApproval,
    Capability,
    CapabilityVersion,
)
from app.db.models.audit import AuditLog
from app.db.models.college import College, CollegeAlias
from app.db.models.connection import ConnectionRequest, ConnectionStatusHistory
from app.db.models.document import ProcessingJob, UploadedDocument
from app.db.models.linkedin_profile import LinkedInProfile
from app.db.models.matching import MutualConnectionCheck, StudentProfileMatch
from app.db.models.notification import Notification
from app.db.models.profile import Profile, UserNetworkingSettings
from app.db.models.report import ExcelReport
from app.db.models.student import Student
from app.db.models.user_connection import UserConnection

__all__ = [
    "AgentConversation",
    "AgentMessage",
    "AgentPendingApproval",
    "AuditLog",
    "Capability",
    "CapabilityVersion",
    "College",
    "CollegeAlias",
    "ConnectionRequest",
    "ConnectionStatusHistory",
    "ExcelReport",
    "LinkedInProfile",
    "MutualConnectionCheck",
    "Notification",
    "ProcessingJob",
    "Profile",
    "Student",
    "StudentProfileMatch",
    "UploadedDocument",
    "UserConnection",
    "UserNetworkingSettings",
]
