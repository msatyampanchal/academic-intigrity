"""Import every module so Base.metadata is complete for Alembic."""

from app.models.analysis import (
    AiDetectionResult,
    AnalysisJob,
    AnalysisResult,
    Citation,
    CitationVerification,
    ManuscriptReference,
    SentenceAnalysis,
    SimilarityMatch,
    SourceDocument,
    SourcePassage,
    SourceSentence,
)
from app.models.base import Base
from app.models.billing import CreditTransaction, Payment, Subscription, SubscriptionPlan
from app.models.identity import (
    ConsentRecord,
    Notification,
    Permission,
    Role,
    RolePermission,
    User,
    UserSession,
    UserToken,
)
from app.models.manuscript import DocumentChunk, DocumentSection, Manuscript, ManuscriptVersion
from app.models.ops import ApiUsage, AuditLog, Report, ReportExport, SupportTicket
from app.models.organisation import (
    DataRetentionSetting,
    Department,
    Organisation,
    OrganisationInvitation,
    OrganisationMember,
    OrganisationMemberRole,
)
from app.models.review import PeerReview, ReviewerAssignment, ReviewerComment

__all__ = [
    "AiDetectionResult",
    "AnalysisJob",
    "AnalysisResult",
    "ApiUsage",
    "AuditLog",
    "Base",
    "Citation",
    "CitationVerification",
    "ConsentRecord",
    "CreditTransaction",
    "DataRetentionSetting",
    "Department",
    "DocumentChunk",
    "DocumentSection",
    "Manuscript",
    "ManuscriptReference",
    "ManuscriptVersion",
    "Notification",
    "Organisation",
    "OrganisationInvitation",
    "OrganisationMember",
    "OrganisationMemberRole",
    "Payment",
    "PeerReview",
    "Permission",
    "Report",
    "ReportExport",
    "ReviewerAssignment",
    "ReviewerComment",
    "Role",
    "RolePermission",
    "SentenceAnalysis",
    "SimilarityMatch",
    "SourceDocument",
    "SourcePassage",
    "SourceSentence",
    "Subscription",
    "SubscriptionPlan",
    "SupportTicket",
    "User",
    "UserSession",
    "UserToken",
]
