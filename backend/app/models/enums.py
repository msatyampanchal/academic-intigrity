from enum import StrEnum


class RoleScope(StrEnum):
    platform = "platform"
    organisation = "organisation"


class OrganisationKind(StrEnum):
    personal = "personal"
    institution = "institution"
    journal = "journal"
    publisher = "publisher"


class TokenPurpose(StrEnum):
    verify_email = "verify_email"
    reset_password = "reset_password"  # noqa: S105


class ConsentType(StrEnum):
    terms_of_service = "terms_of_service"
    privacy_policy = "privacy_policy"
    external_processing = "external_processing"
    shared_similarity_index = "shared_similarity_index"
    model_training = "model_training"


class DocumentFormat(StrEnum):
    pdf = "pdf"
    docx = "docx"
    txt = "txt"
    rtf = "rtf"
    odt = "odt"
    tex = "tex"


class ScanStatus(StrEnum):
    not_scanned = "not_scanned"
    clean = "clean"


class ExtractionStatus(StrEnum):
    pending = "pending"
    completed = "completed"
    failed = "failed"


class SubscriptionStatus(StrEnum):
    trialing = "trialing"
    active = "active"
    past_due = "past_due"
    cancelled = "cancelled"
    expired = "expired"


class PaymentProvider(StrEnum):
    razorpay = "razorpay"
    stripe = "stripe"


class PaymentStatus(StrEnum):
    pending = "pending"
    succeeded = "succeeded"
    failed = "failed"
    refunded = "refunded"


class CreditReason(StrEnum):
    plan_grant = "plan_grant"
    purchase = "purchase"
    reservation = "reservation"
    release = "release"
    adjustment = "adjustment"
    expiry = "expiry"


class AnalysisType(StrEnum):
    similarity = "similarity"
    ai_detection = "ai_detection"
    citations = "citations"
    integrity = "integrity"
    writing_quality = "writing_quality"
    comparison = "comparison"


class JobStatus(StrEnum):
    uploaded = "uploaded"
    validating = "validating"
    extracting = "extracting"
    analysing_similarity = "analysing_similarity"
    analysing_ai_indicators = "analysing_ai_indicators"
    verifying_citations = "verifying_citations"
    analysing_integrity = "analysing_integrity"
    analysing_writing = "analysing_writing"
    generating_report = "generating_report"
    completed = "completed"
    failed = "failed"
    cancelled = "cancelled"


class ResultOutcome(StrEnum):
    """An engine that cannot reach a sound result must say so rather than emit a score."""

    conclusive = "conclusive"
    inconclusive = "inconclusive"
    unavailable = "unavailable"


class MatchClassification(StrEnum):
    exact = "exact"
    near_exact = "near_exact"
    potential_paraphrase = "potential_paraphrase"
    semantic = "semantic"
    quoted = "quoted"
    cited = "cited"
    reference_list = "reference_list"
    standard_terminology = "standard_terminology"
    potential_unattributed = "potential_unattributed"


class AiIndicatorLevel(StrEnum):
    low = "low"
    moderate = "moderate"
    high = "high"
    insufficient_evidence = "insufficient_evidence"
    inconclusive = "inconclusive"


class VerificationStatus(StrEnum):
    metadata_verified = "metadata_verified"
    metadata_mismatch = "metadata_mismatch"
    not_found = "not_found"
    retracted = "retracted"
    unchecked = "unchecked"


class ClaimSupport(StrEnum):
    supported = "supported"
    partially_supported = "partially_supported"
    not_supported = "not_supported"
    source_inaccessible = "source_inaccessible"
    not_assessed = "not_assessed"


class ReviewStatus(StrEnum):
    draft = "draft"
    submitted = "submitted"


class AssignmentStatus(StrEnum):
    invited = "invited"
    accepted = "accepted"
    declined = "declined"
    completed = "completed"
    revoked = "revoked"


class Recommendation(StrEnum):
    accept = "accept"
    minor_revision = "minor_revision"
    major_revision = "major_revision"
    reject = "reject"
    further_assessment = "further_assessment"


class CommentVisibility(StrEnum):
    private = "private"
    editor_only = "editor_only"
    authors = "authors"


class SuggestionState(StrEnum):
    """AI-drafted review text stays 'proposed' until the reviewer acts on it."""

    human = "human"
    proposed = "proposed"
    approved = "approved"
    edited = "edited"
    rejected = "rejected"


class ReportType(StrEnum):
    full_technical = "full_technical"
    summary = "summary"
    scholar = "scholar"
    peer_review = "peer_review"
    editorial = "editorial"
    institutional = "institutional"
    comparison = "comparison"


class TicketStatus(StrEnum):
    open = "open"
    in_progress = "in_progress"
    resolved = "resolved"
    closed = "closed"
