from datetime import datetime
from decimal import Decimal

from pydantic import BaseModel, ConfigDict, EmailStr, Field


class RegisterRequest(BaseModel):
    email: EmailStr
    password: str = Field(min_length=12, max_length=128)


class LoginRequest(BaseModel):
    email: EmailStr
    password: str = Field(min_length=1, max_length=128)


class UserResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    email: EmailStr
    role: str
    is_active: bool
    email_verified: bool
    created_at: datetime


class TokenResponse(BaseModel):
    access_token: str
    token_type: str = "bearer"
    expires_in: int
    user: UserResponse


from typing import Literal
from pydantic import HttpUrl


NEWS_CONTENT_TYPES = (
    "news", "report", "analysis", "opinion", "interview", "feature",
    "investigative", "photo_gallery", "video", "podcast", "announcement", "newsletter",
)


class NewsTagInput(BaseModel):
    name: str = Field(min_length=2, max_length=60)
    slug: str = Field(min_length=2, max_length=80, pattern=r"^[a-z0-9]+(?:-[a-z0-9]+)*$")


class NewsTagResponse(BaseModel):
    id: str
    name: str
    slug: str


class NewsDraftCreate(BaseModel):
    slug: str = Field(min_length=3, max_length=160, pattern=r"^[a-z0-9]+(?:-[a-z0-9]+)*$")
    title: str = Field(min_length=8, max_length=300)
    subtitle: str | None = Field(default=None, max_length=500)
    summary: str = Field(min_length=20, max_length=3000)
    body: str = Field(min_length=50, max_length=100000)
    category_id: str | None = None
    content_type: Literal[
        "news", "report", "analysis", "opinion", "interview", "feature",
        "investigative", "photo_gallery", "video", "podcast", "announcement", "newsletter",
    ] = "news"
    tags: list[NewsTagInput] = Field(default_factory=list, max_length=20)
    edit_note: str | None = Field(default="Initial draft", max_length=500)


class NewsDraftUpdate(BaseModel):
    title: str | None = Field(default=None, min_length=8, max_length=300)
    subtitle: str | None = Field(default=None, max_length=500)
    summary: str | None = Field(default=None, min_length=20, max_length=3000)
    body: str | None = Field(default=None, min_length=50, max_length=100000)
    category_id: str | None = None
    content_type: Literal[
        "news", "report", "analysis", "opinion", "interview", "feature",
        "investigative", "photo_gallery", "video", "podcast", "announcement", "newsletter",
    ] | None = None
    tags: list[NewsTagInput] | None = Field(default=None, max_length=20)
    edit_note: str = Field(default="Content update", max_length=500)


class NewsSourceCreate(BaseModel):
    title: str = Field(min_length=2, max_length=250)
    url: HttpUrl
    source_type: Literal[
        "official", "news_agency", "independent_media", "academic",
        "public_database", "document", "interview", "eyewitness", "other"
    ] = "other"
    confidentiality_level: Literal["public", "confidential", "anonymous"] = "public"
    note: str | None = Field(default=None, max_length=5000)


class NewsSourceReviewRequest(BaseModel):
    decision: Literal["verified", "disputed", "needs_more_evidence", "unavailable"]
    review_method: Literal[
        "primary_document",
        "official_record",
        "direct_contact",
        "cross_source_corroboration",
        "archived_copy",
        "other",
    ]
    evidence_note: str = Field(min_length=30, max_length=10000)
    evidence_digest: str | None = Field(default=None, min_length=64, max_length=64, pattern=r"^[a-fA-F0-9]{64}$")


class NewsSourceLifecycleUpdate(BaseModel):
    lifecycle_status: Literal["active", "disputed", "unavailable", "archived", "superseded"]
    reason: str = Field(min_length=20, max_length=3000)


class NewsSourceReviewResponse(BaseModel):
    id: str
    source_id: str
    version_number: int
    reviewer_user_id: str | None
    decision: str
    review_method: str
    evidence_note: str | None
    evidence_digest: str | None
    created_at: datetime


class EditorialDecisionRequest(BaseModel):
    decision: Literal["approved", "revision_required", "rejected"]
    note: str | None = Field(default=None, max_length=10000)


class NewsDraftResponse(BaseModel):
    id: str
    slug: str
    title: str
    subtitle: str | None
    summary: str
    body: str
    content_type: str = "news"
    tags: list[NewsTagResponse] = Field(default_factory=list)
    status: str
    risk_level: str
    risk_assessment_note: str | None
    scheduled_publish_at: datetime | None
    scheduled_by_user_id: str | None
    retracted_at: datetime | None
    retraction_note: str | None
    current_version_number: int
    published_version_number: int | None
    author_user_id: str
    created_at: datetime
    updated_at: datetime


class ReporterPublicSummary(BaseModel):
    slug: str
    display_name: str
    job_title: str | None
    expertise: list[str]
    image_url: str | None


class ReporterArticleSummary(BaseModel):
    slug: str
    title: str
    summary: str
    published_at: datetime


class ReporterProfileInput(BaseModel):
    slug: str = Field(min_length=2, max_length=160, pattern=r"^[a-z0-9]+(?:-[a-z0-9]+)*$")
    display_name: str = Field(min_length=2, max_length=180)
    job_title: str | None = Field(default=None, max_length=120)
    expertise: list[str] = Field(default_factory=list, max_length=12)
    biography: str | None = Field(default=None, max_length=5000)
    image_url: HttpUrl | None = None


class ReporterProfileManagerInput(ReporterProfileInput):
    is_public: bool = False


class ReporterProfilePublicResponse(ReporterPublicSummary):
    biography: str | None
    article_count: int
    latest_articles: list[ReporterArticleSummary]


class ReporterProfileListResponse(ReporterPublicSummary):
    article_count: int


class ReporterProfileSelfResponse(ReporterProfileInput):
    is_public: bool
    created_at: datetime
    updated_at: datetime


class ReporterProfileAdminResponse(ReporterProfileSelfResponse):
    user_id: str
    email: EmailStr


from typing import Literal
from pydantic import HttpUrl

MediaType = Literal["image", "video", "audio", "document", "illustration", "infographic", "other"]
MediaLicenseCode = Literal["public_domain", "cc0", "cc_by_4_0", "cc_by_sa_4_0", "cc_by_nc_4_0", "cc_by_nd_4_0", "cc_by_nc_sa_4_0", "editorial_permission", "direct_permission", "all_rights_reserved", "custom", "unknown"]
MediaUsage = Literal["web", "print", "social", "newsletter", "broadcast", "archive", "internal"]
MediaRightsStatus = Literal["pending", "cleared", "restricted", "disputed", "rejected"]
MediaRightsDecision = Literal["cleared", "restricted", "disputed", "rejected"]


class MediaAssetCreateRequest(BaseModel):
    title: str = Field(min_length=2, max_length=200)
    media_type: MediaType
    storage_url: HttpUrl
    origin_url: HttpUrl | None = None
    creator_name: str = Field(min_length=2, max_length=180)
    rights_holder: str = Field(min_length=2, max_length=180)
    license_code: MediaLicenseCode = "unknown"
    license_url: HttpUrl | None = None
    permitted_uses: list[MediaUsage] = Field(default_factory=list, max_length=7)
    publication_restrictions: str | None = Field(default=None, max_length=4000)
    required_attribution: str | None = Field(default=None, max_length=1000)
    evidence_url: HttpUrl | None = None
    rights_expires_at: datetime | None = None
    article_slug: str | None = Field(default=None, min_length=1, max_length=160)
    version_number: int | None = Field(default=None, ge=1)
    usage_context: MediaUsage = "web"
    alt_text: str | None = Field(default=None, max_length=500)
    caption: str | None = Field(default=None, max_length=2000)
    display_order: int = Field(default=0, ge=0, le=10000)


class MediaAssetUpdateRequest(BaseModel):
    title: str | None = Field(default=None, min_length=2, max_length=200)
    media_type: MediaType | None = None
    storage_url: HttpUrl | None = None
    origin_url: HttpUrl | None = None
    creator_name: str | None = Field(default=None, min_length=2, max_length=180)
    rights_holder: str | None = Field(default=None, min_length=2, max_length=180)
    license_code: MediaLicenseCode | None = None
    license_url: HttpUrl | None = None
    permitted_uses: list[MediaUsage] | None = Field(default=None, max_length=7)
    publication_restrictions: str | None = Field(default=None, max_length=4000)
    required_attribution: str | None = Field(default=None, max_length=1000)
    evidence_url: HttpUrl | None = None
    rights_expires_at: datetime | None = None
    is_active: bool | None = None


class MediaAttachmentRequest(BaseModel):
    article_slug: str = Field(min_length=1, max_length=160)
    version_number: int = Field(ge=1)
    usage_context: MediaUsage = "web"
    alt_text: str | None = Field(default=None, max_length=500)
    caption: str | None = Field(default=None, max_length=2000)
    display_order: int = Field(default=0, ge=0, le=10000)


class MediaRightsReviewRequest(BaseModel):
    decision: MediaRightsDecision
    note: str | None = Field(default=None, max_length=3000)
    rights_expires_at: datetime | None = None


class MediaAssetAttachmentResponse(BaseModel):
    id: str
    article_slug: str
    version_number: int
    usage_context: MediaUsage
    alt_text: str | None
    caption: str | None
    display_order: int
    created_at: datetime


class MediaRightsEventResponse(BaseModel):
    id: str
    actor_user_id: str | None
    event_type: str
    from_status: MediaRightsStatus | None
    to_status: MediaRightsStatus | None
    note: str | None
    changed_fields: list[str]
    created_at: datetime


class MediaAssetAdminResponse(BaseModel):
    id: str
    title: str
    media_type: MediaType
    storage_url: str
    origin_url: HttpUrl | None
    upload_source: Literal["external", "uploaded"]
    storage_key: str | None
    original_filename: str | None
    detected_mime_type: str | None
    sha256_digest: str | None
    file_size_bytes: int | None
    scan_status: Literal["not_applicable", "clean", "infected", "failed"]
    scan_engine: str | None
    scanned_at: datetime | None
    creator_name: str
    rights_holder: str
    license_code: MediaLicenseCode
    license_url: HttpUrl | None
    permitted_uses: list[MediaUsage]
    publication_restrictions: str | None
    required_attribution: str | None
    evidence_url: HttpUrl | None
    rights_status: Literal["pending", "cleared", "restricted", "disputed", "rejected", "expired"]
    rights_expires_at: datetime | None
    rights_verified_at: datetime | None
    rights_review_note: str | None
    reviewed_by_user_id: str | None
    is_active: bool
    created_at: datetime
    attachments: list[MediaAssetAttachmentResponse] = Field(default_factory=list)
    history: list[MediaRightsEventResponse] = Field(default_factory=list)


class MediaAssetListResponse(BaseModel):
    items: list[MediaAssetAdminResponse]
    total: int
    limit: int
    offset: int


class PublishedMediaAssetResponse(BaseModel):
    id: str
    title: str
    media_type: MediaType
    media_url: str
    alt_text: str | None
    caption: str | None
    creator_name: str
    rights_holder: str
    license_code: MediaLicenseCode
    attribution: str | None
    usage_context: MediaUsage


class NewsPublicResponse(BaseModel):
    id: str
    slug: str
    title: str
    subtitle: str | None
    summary: str
    body: str
    content_type: str = "news"
    tags: list[NewsTagResponse] = Field(default_factory=list)
    category_id: str | None
    published_at: datetime
    reporter: ReporterPublicSummary | None = None
    media_assets: list[PublishedMediaAssetResponse] = Field(default_factory=list)
    version_number: int
    public_notice_type: str | None = None
    public_notice: str | None = None
    public_notice_at: datetime | None = None


CommentReportReason = Literal["spam", "abuse", "threat", "privacy", "misinformation", "other"]
CommentModerationStatus = Literal["approved", "rejected", "hidden", "spam"]


class NewsCommentCreateRequest(BaseModel):
    content: str = Field(min_length=3, max_length=3000)
    parent_id: str | None = Field(default=None, max_length=36)


class NewsCommentEditRequest(BaseModel):
    content: str = Field(min_length=3, max_length=3000)


class NewsCommentReportRequest(BaseModel):
    reason: CommentReportReason
    details: str | None = Field(default=None, min_length=10, max_length=1000)


class NewsCommentAppealCreateRequest(BaseModel):
    reason: str = Field(min_length=20, max_length=1200)


class NewsCommentPublicResponse(BaseModel):
    id: str
    parent_id: str | None
    content: str
    author_label: str
    created_at: datetime
    updated_at: datetime
    edited_at: datetime | None


class NewsCommentPublicListResponse(BaseModel):
    items: list[NewsCommentPublicResponse]
    total: int
    page: int
    page_size: int


class NewsCommentMineResponse(BaseModel):
    id: str
    article_slug: str
    article_title: str
    parent_id: str | None
    content: str
    status: Literal["pending", "approved", "rejected", "hidden", "reported", "spam"]
    report_count: int
    moderation_reason: str | None
    created_at: datetime
    updated_at: datetime
    edited_at: datetime | None


class NewsCommentMineListResponse(BaseModel):
    items: list[NewsCommentMineResponse]
    total: int
    page: int
    page_size: int


class NewsCommentModerationRequest(BaseModel):
    status: CommentModerationStatus
    reason: str | None = Field(default=None, max_length=1200)


class NewsCommentAdminResponse(BaseModel):
    id: str
    article_slug: str
    article_title: str
    author_user_id: str | None
    author_email: EmailStr | None
    parent_id: str | None
    content: str
    status: Literal["pending", "approved", "rejected", "hidden", "reported", "spam"]
    report_count: int
    moderation_reason: str | None
    created_at: datetime
    updated_at: datetime
    moderated_at: datetime | None


class NewsCommentAdminListResponse(BaseModel):
    items: list[NewsCommentAdminResponse]
    total: int
    page: int
    page_size: int


class NewsCommentAppealResponse(BaseModel):
    id: str
    comment_id: str
    article_slug: str
    article_title: str
    appellant_email: EmailStr | None
    reason: str
    status: Literal["pending", "accepted", "rejected"]
    reviewer_note: str | None
    created_at: datetime
    reviewed_at: datetime | None


class NewsCommentAppealModerationRequest(BaseModel):
    status: Literal["accepted", "rejected"]
    reviewer_note: str = Field(min_length=10, max_length=1200)


class NewsCommentReportAdminResponse(BaseModel):
    id: str
    comment_id: str
    article_slug: str
    article_title: str
    reporter_email: EmailStr | None
    reason: CommentReportReason
    details: str | None
    status: Literal["open", "dismissed", "actioned"]
    created_at: datetime


class NewsCommentReportListResponse(BaseModel):
    items: list[NewsCommentReportAdminResponse]
    total: int
    page: int
    page_size: int


class NewsCommentUserBlockCreateRequest(BaseModel):
    reason: str = Field(min_length=10, max_length=1200)
    expires_at: datetime | None = None


class NewsCommentUserBlockLiftRequest(BaseModel):
    reason: str = Field(min_length=10, max_length=1200)


class NewsCommentUserBlockResponse(BaseModel):
    id: str
    user_id: str
    user_email: EmailStr | None
    blocked_by_user_id: str | None
    reason: str
    expires_at: datetime | None
    lifted_at: datetime | None
    lifted_by_user_id: str | None
    lift_reason: str | None
    created_at: datetime


class NewsCommentUserBlockListResponse(BaseModel):
    items: list[NewsCommentUserBlockResponse]


class StaffInvitationCreateRequest(BaseModel):
    email: EmailStr
    role_slug: Literal[
        "reporter", "section_editor", "fact_checker", "legal_reviewer", "editor_in_chief"
    ]
    expires_in_days: int = Field(default=7, ge=1, le=30)


class StaffInvitationAcceptRequest(BaseModel):
    token: str = Field(min_length=32, max_length=128)
    password: str = Field(min_length=12, max_length=128)


class StaffInvitationRevokeRequest(BaseModel):
    reason: str = Field(min_length=10, max_length=1200)


class StaffInvitationResponse(BaseModel):
    id: str
    email: EmailStr
    role_slug: str
    created_by_user_id: str | None
    accepted_by_user_id: str | None
    created_at: datetime
    expires_at: datetime
    accepted_at: datetime | None
    revoked_at: datetime | None
    revoke_reason: str | None
    delivery_status: Literal["sending", "sent", "failed", "unknown"]
    delivery_updated_at: datetime | None


class HomepageSectionInput(BaseModel):
    id: str | None = None
    section_key: str = Field(min_length=2, max_length=80, pattern=r"^[a-z0-9]+(?:-[a-z0-9]+)*$")
    title: str = Field(min_length=2, max_length=160)
    section_type: Literal["lead", "breaking", "featured", "latest", "category", "custom"]
    category_id: str | None = None
    selected_article_ids: list[str] = Field(default_factory=list, max_length=30)
    display_order: int = Field(default=0, ge=0, le=10000)
    story_limit: int = Field(default=4, ge=1, le=30)
    is_visible: bool = True
    starts_at: datetime | None = None
    ends_at: datetime | None = None
    theme: Literal["editorial", "compact", "image-led"] = "editorial"
    breaking_priority: Literal["normal", "important", "urgent", "critical"] = "normal"


class HomepageLayoutUpdate(BaseModel):
    theme: Literal["editorial", "classic", "minimal", "magazine"] = "editorial"
    sections: list[HomepageSectionInput] = Field(max_length=100)


class HomepageSectionResponse(BaseModel):
    id: str
    section_key: str
    title: str
    section_type: str
    category_id: str | None
    selected_article_ids: list[str]
    display_order: int
    story_limit: int
    is_visible: bool
    starts_at: datetime | None
    ends_at: datetime | None
    theme: str
    breaking_priority: str
    created_at: datetime
    updated_at: datetime


class HomepageStoryResponse(BaseModel):
    id: str
    slug: str
    title: str
    subtitle: str | None
    summary: str
    category_id: str | None
    published_at: datetime
    version_number: int


class HomepageSectionAdminResponse(HomepageSectionResponse):
    selected_stories: list[HomepageStoryResponse]


class HomepageLayoutResponse(BaseModel):
    theme: str
    sections: list[HomepageSectionAdminResponse]


class HomepagePublicSectionResponse(HomepageSectionResponse):
    stories: list[HomepageStoryResponse]


class HomepagePublicResponse(BaseModel):
    theme: str
    sections: list[HomepagePublicSectionResponse]


class NewsVersionResponse(BaseModel):
    version_number: int
    title: str
    subtitle: str | None
    summary: str
    body: str
    edit_note: str | None
    created_by_user_id: str
    created_at: datetime



class NewsCategoryCreate(BaseModel):
    name: str = Field(min_length=2, max_length=120)
    slug: str = Field(min_length=2, max_length=160, pattern=r"^[a-z0-9]+(?:-[a-z0-9]+)*$")
    description: str | None = Field(default=None, max_length=500)
    parent_id: str | None = None
    image_url: HttpUrl | None = None
    responsible_user_id: str | None = None
    seo_title: str | None = Field(default=None, max_length=180)
    seo_description: str | None = Field(default=None, max_length=320)
    display_order: int = Field(default=0, ge=0, le=10000)


class NewsCategoryUpdate(BaseModel):
    name: str | None = Field(default=None, min_length=2, max_length=120)
    slug: str | None = Field(default=None, min_length=2, max_length=160, pattern=r"^[a-z0-9]+(?:-[a-z0-9]+)*$")
    description: str | None = Field(default=None, max_length=500)
    parent_id: str | None = None
    image_url: HttpUrl | None = None
    responsible_user_id: str | None = None
    seo_title: str | None = Field(default=None, max_length=180)
    seo_description: str | None = Field(default=None, max_length=320)
    display_order: int | None = Field(default=None, ge=0, le=10000)
    is_active: bool | None = None


class NewsCategoryResponse(BaseModel):
    id: str
    name: str
    slug: str
    description: str | None
    parent_id: str | None = None
    image_url: str | None = None
    seo_title: str | None = None
    seo_description: str | None = None
    display_order: int


class NewsCategoryAdminResponse(NewsCategoryResponse):
    responsible_user_id: str | None
    is_active: bool
    created_at: datetime
    updated_at: datetime


class NewsCategoryStaffCandidate(BaseModel):
    id: str
    email: EmailStr
    roles: list[str]



class NewsTipCreate(BaseModel):
    reporter_name: str | None = Field(default=None, max_length=200)
    contact_email: EmailStr | None = None
    title: str = Field(min_length=8, max_length=250)
    description: str = Field(min_length=30, max_length=20000)
    category: str | None = Field(default=None, max_length=120)
    event_location: str | None = Field(default=None, max_length=250)
    occurred_at: datetime | None = None
    confidentiality: bool = True
    consent: bool


class NewsTipCreatedResponse(BaseModel):
    tracking_code: str
    status: str
    created_at: datetime


class NewsTipStatusResponse(BaseModel):
    status: str
    public_note: str | None
    created_at: datetime
    updated_at: datetime


class NewsTipQueueItemResponse(BaseModel):
    id: str
    title: str | None
    category: str | None
    event_location: str | None
    confidentiality: bool
    status: str
    created_at: datetime


class NewsTipStatusUpdate(BaseModel):
    status: Literal[
        "initial_review", "assigned", "under_investigation",
        "more_information_required", "accepted", "rejected", "closed"
    ]
    public_note: str | None = Field(default=None, max_length=1000)
    internal_note: str | None = Field(default=None, max_length=10000)


class NewsTipPrivateDetailResponse(BaseModel):
    id: str
    reporter_name: str | None
    contact_email: EmailStr | None
    title: str
    description: str
    category: str | None
    event_location: str | None
    occurred_at: datetime | None
    confidentiality: bool
    status: str
    public_note: str | None
    internal_note: str | None
    created_at: datetime
    updated_at: datetime



class AuditEventResponse(BaseModel):
    id: str
    actor_user_id: str | None
    actor_type: str
    action: str
    resource_type: str
    resource_id: str | None
    outcome: str
    metadata_json: dict
    request_id: str | None
    created_at: datetime



class AuthLockedAccountItem(BaseModel):
    user_id: str
    masked_email: str
    failed_attempts: int
    locked_until: datetime
    last_failed_at: datetime | None


class AuthAbuseFingerprintMetric(BaseModel):
    fingerprint_prefix: str
    event_count: int
    failed_attempts: int
    lockout_events: int
    blocked_attempts: int


class AuthSecurityDashboardResponse(BaseModel):
    generated_at: datetime
    period_start: datetime
    period_hours: int
    failed_logins: int
    lockout_events: int
    blocked_attempts: int
    active_locked_accounts: int
    locked_accounts: list[AuthLockedAccountItem] = Field(default_factory=list)
    top_account_fingerprints: list[AuthAbuseFingerprintMetric] = Field(default_factory=list)
    top_client_fingerprints: list[AuthAbuseFingerprintMetric] = Field(default_factory=list)
    sampled_event_count: int
    event_sample_truncated: bool



class NewsSourceResponse(BaseModel):
    id: str
    version_number: int
    title: str
    url: HttpUrl | None
    source_type: str
    note: str | None
    created_by_user_id: str | None
    confidentiality_level: str
    lifecycle_status: str
    is_redacted: bool
    latest_review_decision: str | None
    created_at: datetime


class NewsApprovalResponse(BaseModel):
    id: str
    version_number: int
    approver_user_id: str
    decision: str
    note: str | None
    created_at: datetime


class NewsEditorialDetailResponse(BaseModel):
    article: NewsDraftResponse
    versions: list[NewsVersionResponse]
    sources: list[NewsSourceResponse]
    source_reviews: list[NewsSourceReviewResponse] = Field(default_factory=list)
    approvals: list[NewsApprovalResponse]
    fact_checks: list["NewsFactCheckResponse"] = Field(default_factory=list)
    legal_reviews: list["NewsLegalReviewResponse"] = Field(default_factory=list)
    lifecycle_events: list["NewsLifecycleEventResponse"] = Field(default_factory=list)



class AuthSessionResponse(BaseModel):
    id: str
    created_at: datetime
    expires_at: datetime
    revoked_at: datetime | None
    is_current: bool



class EmailVerificationRequest(BaseModel):
    token: str = Field(min_length=32, max_length=128)


class EmailAddressRequest(BaseModel):
    email: EmailStr


class PasswordResetRequest(BaseModel):
    token: str = Field(min_length=32, max_length=128)
    new_password: str = Field(min_length=12, max_length=128)


class GenericMessageResponse(BaseModel):
    message: str



class MfaChallengeResponse(BaseModel):
    mfa_required: bool = True
    challenge_token: str
    expires_in: int


class MfaLoginRequest(BaseModel):
    challenge_token: str = Field(min_length=32, max_length=4096)
    code: str = Field(min_length=6, max_length=32)


class MfaSetupRequest(BaseModel):
    password: str = Field(min_length=1, max_length=128)


class MfaSetupResponse(BaseModel):
    secret: str
    provisioning_uri: str
    expires_in: int


class MfaEnableRequest(BaseModel):
    password: str = Field(min_length=1, max_length=128)
    code: str = Field(min_length=6, max_length=8)


class MfaDisableRequest(BaseModel):
    password: str = Field(min_length=1, max_length=128)
    code: str = Field(min_length=6, max_length=32)


class MfaRecoveryCodesResponse(BaseModel):
    recovery_codes: list[str]
    message: str


class MfaStatusResponse(BaseModel):
    enabled: bool
    remaining_recovery_codes: int



class NewsRiskUpdate(BaseModel):
    risk_level: Literal["routine", "sensitive", "high"]
    rationale: str = Field(min_length=10, max_length=2000)


class FactCheckEvidenceItem(BaseModel):
    claim: str = Field(min_length=8, max_length=1000)
    source_title: str = Field(min_length=2, max_length=250)
    source_url: HttpUrl
    finding: str = Field(min_length=10, max_length=2000)
    excerpt: str | None = Field(default=None, max_length=2000)


class FactCheckDecisionRequest(BaseModel):
    decision: Literal["verified", "revision_required", "disputed"]
    evidence_items: list[FactCheckEvidenceItem] = Field(min_length=1, max_length=30)
    note: str | None = Field(default=None, max_length=10000)


class LegalReviewRequest(BaseModel):
    decision: Literal["cleared", "revision_required", "hold"]
    areas_reviewed: list[
        Literal[
            "defamation",
            "privacy",
            "copyright",
            "court_order",
            "election_sensitivity",
            "minors",
            "national_security",
            "other",
        ]
    ] = Field(min_length=1, max_length=8)
    rationale: str = Field(min_length=20, max_length=10000)


class NewsFactCheckResponse(BaseModel):
    id: str
    version_number: int
    reviewer_user_id: str
    decision: str
    evidence_items: list[FactCheckEvidenceItem]
    note: str | None
    created_at: datetime


class NewsLegalReviewResponse(BaseModel):
    id: str
    version_number: int
    reviewer_user_id: str
    decision: str
    areas_reviewed: list[str]
    rationale: str
    created_at: datetime



class AIProviderCreate(BaseModel):
    slug: str = Field(min_length=2, max_length=80, pattern=r"^[a-z0-9]+(?:-[a-z0-9]+)*$")
    display_name: str = Field(min_length=2, max_length=160)
    provider_type: Literal["openai_compatible", "anthropic", "gemini", "ollama"]
    base_url: str | None = Field(default=None, max_length=500)
    api_key: str | None = Field(default=None, min_length=8, max_length=4096)
    enabled: bool = False


class AIProviderUpdate(BaseModel):
    display_name: str | None = Field(default=None, min_length=2, max_length=160)
    base_url: str | None = Field(default=None, min_length=8, max_length=500)
    api_key: str | None = Field(default=None, min_length=8, max_length=4096)
    enabled: bool | None = None


class AIProviderResponse(BaseModel):
    id: str
    slug: str
    display_name: str
    provider_type: str
    base_url: str
    has_credential: bool
    enabled: bool
    created_at: datetime
    updated_at: datetime


class AIModelCreate(BaseModel):
    provider_id: str
    model_key: str = Field(min_length=1, max_length=200)
    display_name: str = Field(min_length=2, max_length=200)
    max_context_tokens: int = Field(default=8192, ge=1, le=2000000)
    capabilities: list[str] = Field(default_factory=list, max_length=30)
    supported_tasks: list[str] = Field(default_factory=list, max_length=30)
    billing_tier: Literal["free", "paid", "unknown"] = "unknown"
    license_name: str | None = Field(default=None, max_length=200)
    commercial_use_allowed: bool | None = None
    input_cost_per_million: float | None = Field(default=None, ge=0, le=100000)
    output_cost_per_million: float | None = Field(default=None, ge=0, le=100000)
    enabled: bool = False


class AIModelUpdate(BaseModel):
    display_name: str | None = Field(default=None, min_length=2, max_length=200)
    max_context_tokens: int | None = Field(default=None, ge=1, le=2000000)
    capabilities: list[str] | None = Field(default=None, max_length=30)
    supported_tasks: list[str] | None = Field(default=None, max_length=30)
    billing_tier: Literal["free", "paid", "unknown"] | None = None
    license_name: str | None = Field(default=None, max_length=200)
    commercial_use_allowed: bool | None = None
    input_cost_per_million: float | None = Field(default=None, ge=0, le=100000)
    output_cost_per_million: float | None = Field(default=None, ge=0, le=100000)
    enabled: bool | None = None


class AIModelResponse(BaseModel):
    id: str
    provider_id: str
    provider_slug: str
    model_key: str
    display_name: str
    max_context_tokens: int
    capabilities: list[str]
    supported_tasks: list[str]
    billing_tier: str
    license_name: str | None
    commercial_use_allowed: bool | None
    input_cost_per_million: float | None
    output_cost_per_million: float | None
    enabled: bool
    created_at: datetime
    updated_at: datetime


class AIGatewayPolicyUpdate(BaseModel):
    ai_enabled: bool = False
    autonomy_level: int = Field(default=0, ge=0, le=5)
    allow_paid_models: bool = False
    daily_request_limit: int = Field(default=500, ge=1, le=1000000)
    daily_token_limit: int = Field(default=1000000, ge=1, le=1000000000)
    monthly_budget_usd: float | None = Field(default=None, ge=0, le=100000000)
    max_output_tokens: int = Field(default=4096, ge=1, le=32768)
    default_model_id: str | None = None
    fallback_model_id: str | None = None
    task_routes: dict[str, str] = Field(default_factory=dict)


class EmergencyStopRequest(BaseModel):
    reason: str = Field(min_length=15, max_length=1000)


class EmergencyStopResponse(BaseModel):
    emergency_kill_switch: bool
    reason: str
    triggered_at: datetime
    queued_cancelled: int
    running_stop_requested: int


class EmergencyRecoveryRequest(BaseModel):
    confirmation: Literal["RESUME_AUTONOMOUS_AI"]
    reason: str = Field(min_length=20, max_length=1000)


class EmergencyRecoveryResponse(BaseModel):
    emergency_kill_switch: bool
    ai_enabled: bool
    autonomy_level: int
    recovered_at: datetime
    message: str


class AIGatewayPolicyResponse(BaseModel):
    ai_enabled: bool
    emergency_kill_switch: bool
    emergency_kill_reason: str | None
    emergency_kill_triggered_at: datetime | None
    emergency_kill_triggered_by_user_id: str | None
    emergency_kill_recovered_at: datetime | None
    emergency_kill_recovered_by_user_id: str | None
    autonomy_level: int
    allow_paid_models: bool
    daily_request_limit: int
    daily_token_limit: int
    monthly_budget_usd: float | None
    max_output_tokens: int
    default_model_id: str | None
    fallback_model_id: str | None
    task_routes: dict[str, str]
    updated_by_user_id: str | None
    updated_at: datetime


class AIUsageSummaryResponse(BaseModel):
    requests_today: int
    successful_today: int
    failed_today: int
    input_tokens_today: int
    output_tokens_today: int
    estimated_cost_today_usd: float
    requests_this_month: int
    estimated_cost_this_month_usd: float



class AIAgentTaskCreate(BaseModel):
    agent_slug: str = Field(min_length=2, max_length=80, pattern=r"^[a-z0-9]+(?:-[a-z0-9]+)*$")
    task_type: Literal[
        "draft",
        "copy_edit",
        "summarize",
        "headline_suggestions",
        "claim_extraction",
        "seo",
        "comment_moderation",
    ]
    content: str = Field(min_length=1, max_length=30000)
    instruction: str | None = Field(default=None, max_length=2000)


class AIAgentTaskSummaryResponse(BaseModel):
    id: str
    correlation_id: str
    agent_slug: str
    task_type: str
    status: str
    requires_human_review: bool
    attempts: int
    input_digest: str
    output_digest: str | None
    error_code: str | None
    retry_of_task_id: str | None = None
    selected_model_id: str | None = None
    stop_requested_at: datetime | None = None
    stop_reason: str | None = None
    stop_source: str | None = None
    created_at: datetime
    updated_at: datetime
    completed_at: datetime | None


class AIAgentRunResponse(BaseModel):
    id: str
    attempt_number: int
    provider_id: str | None
    model_id: str | None
    status: str
    input_tokens: int
    output_tokens: int
    latency_ms: int | None
    error_code: str | None
    created_at: datetime
    completed_at: datetime | None


class AIAgentTaskReviewRequest(BaseModel):
    decision: Literal["approved", "revision_requested", "rejected"]
    note: str = Field(min_length=10, max_length=2000)



class AIAgentTaskStopRequest(BaseModel):
    reason: str = Field(min_length=10, max_length=500)


class AIAgentTaskDetailResponse(AIAgentTaskSummaryResponse):
    input_text: str
    output_text: str | None
    review_status: Literal["pending", "approved", "revision_requested", "rejected"] | None = None
    reviewed_by_user_id: str | None = None
    reviewed_at: datetime | None = None
    review_note: str | None = None
    runs: list[AIAgentRunResponse]


class AIAgentDefinitionResponse(BaseModel):
    id: str
    slug: str
    display_name: str
    description: str
    supported_tasks: list[str]
    allowed_roles: list[str]
    allowed_tools: list[str]
    assigned_model_id: str | None = None
    daily_request_limit: int | None = None
    daily_token_limit: int | None = None
    monthly_budget_usd: Decimal | None = None
    enabled: bool
    prompt_version: int
    created_at: datetime
    updated_at: datetime


class AIAgentDefinitionCreate(BaseModel):
    slug: str = Field(min_length=2, max_length=80, pattern=r"^[a-z0-9]+(?:-[a-z0-9]+)*$")
    display_name: str = Field(min_length=2, max_length=160)
    description: str = Field(min_length=10, max_length=500)
    system_prompt: str = Field(min_length=30, max_length=16000)
    supported_tasks: list[Literal[
        "draft", "copy_edit", "summarize", "headline_suggestions", "claim_extraction", "seo", "comment_moderation"
    ]] = Field(min_length=1, max_length=7)
    allowed_roles: list[Literal[
        "reporter", "section_editor", "editor_in_chief", "super_admin", "fact_checker", "legal_reviewer"
    ]] = Field(min_length=1, max_length=6)
    allowed_tools: list[str] = Field(default_factory=list, max_length=10)
    assigned_model_id: str | None = None
    daily_request_limit: int | None = Field(default=None, ge=1, le=1000000)
    daily_token_limit: int | None = Field(default=None, ge=1, le=1000000000)
    monthly_budget_usd: Decimal | None = Field(default=None, ge=Decimal("0"), le=Decimal("1000000"))
    enabled: bool = False


class AIAgentDefinitionUpdate(BaseModel):
    display_name: str | None = Field(default=None, min_length=2, max_length=160)
    description: str | None = Field(default=None, min_length=10, max_length=500)
    system_prompt: str | None = Field(default=None, min_length=30, max_length=16000)
    supported_tasks: list[Literal[
        "draft", "copy_edit", "summarize", "headline_suggestions", "claim_extraction", "seo", "comment_moderation"
    ]] | None = Field(default=None, min_length=1, max_length=7)
    allowed_roles: list[Literal[
        "reporter", "section_editor", "editor_in_chief", "super_admin", "fact_checker", "legal_reviewer"
    ]] | None = Field(default=None, min_length=1, max_length=6)
    allowed_tools: list[str] | None = Field(default=None, max_length=10)
    assigned_model_id: str | None = None
    daily_request_limit: int | None = Field(default=None, ge=1, le=1000000)
    daily_token_limit: int | None = Field(default=None, ge=1, le=1000000000)
    monthly_budget_usd: Decimal | None = Field(default=None, ge=Decimal("0"), le=Decimal("1000000"))
    enabled: bool | None = None


class AIAgentTaskCreateResponse(AIAgentTaskSummaryResponse):
    message: str



class AIAgentWorkflowNodeInput(BaseModel):
    node_key: str = Field(min_length=2, max_length=40, pattern=r"^[a-z0-9][a-z0-9_-]*$")
    agent_slug: str = Field(min_length=2, max_length=80, pattern=r"^[a-z0-9]+(?:-[a-z0-9]+)*$")
    task_type: Literal["draft", "copy_edit", "summarize", "headline_suggestions", "claim_extraction", "seo"]
    depends_on: list[str] = Field(default_factory=list, max_length=11)
    requires_approval: bool = True


class AIAgentWorkflowDefinitionCreate(BaseModel):
    slug: str = Field(min_length=2, max_length=80, pattern=r"^[a-z0-9]+(?:-[a-z0-9]+)*$")
    display_name: str = Field(min_length=2, max_length=180)
    description: str = Field(min_length=10, max_length=1000)
    nodes: list[AIAgentWorkflowNodeInput] = Field(min_length=1, max_length=12)
    enabled: bool = False


class AIAgentWorkflowDefinitionUpdate(BaseModel):
    display_name: str | None = Field(default=None, min_length=2, max_length=180)
    description: str | None = Field(default=None, min_length=10, max_length=1000)
    nodes: list[AIAgentWorkflowNodeInput] | None = Field(default=None, min_length=1, max_length=12)
    enabled: bool | None = None


class AIAgentWorkflowDefinitionResponse(BaseModel):
    id: str
    slug: str
    display_name: str
    description: str
    nodes: list[AIAgentWorkflowNodeInput]
    enabled: bool
    created_at: datetime
    updated_at: datetime


class AIAgentWorkflowRunCreate(BaseModel):
    content: str = Field(min_length=1, max_length=30000)
    idempotency_key: str = Field(min_length=16, max_length=128, pattern=r"^[A-Za-z0-9._:-]+$")


class AIAgentWorkflowNodeRunResponse(BaseModel):
    id: str
    node_key: str
    agent_slug: str
    task_type: str
    depends_on: list[str]
    requires_approval: bool
    status: str
    task_id: str | None
    task_status: str | None = None
    review_decision: str | None = None
    error_code: str | None
    created_at: datetime
    updated_at: datetime
    completed_at: datetime | None


class AIAgentWorkflowRunResponse(BaseModel):
    id: str
    workflow_slug: str
    workflow_name: str
    requested_by_user_id: str
    status: str
    input_digest: str
    idempotency_key: str
    error_code: str | None
    nodes: list[AIAgentWorkflowNodeRunResponse]
    created_at: datetime
    updated_at: datetime
    started_at: datetime | None
    completed_at: datetime | None


class NewsScheduleRequest(BaseModel):
    scheduled_publish_at: datetime = Field(
        description="Timezone-aware UTC or offset-aware date/time for publication"
    )
    note: str | None = Field(default=None, max_length=1000)


class NewsUnpublishRequest(BaseModel):
    reason: str = Field(min_length=20, max_length=2000)


class NewsCorrectionCreate(BaseModel):
    title: str = Field(min_length=8, max_length=300)
    subtitle: str | None = Field(default=None, max_length=500)
    summary: str = Field(min_length=20, max_length=3000)
    body: str = Field(min_length=50, max_length=100000)
    correction_note: str = Field(min_length=20, max_length=2000)


class NewsRetractionRequest(BaseModel):
    reason: str = Field(min_length=30, max_length=5000)


class NewsLifecycleEventResponse(BaseModel):
    id: str
    version_number: int | None
    event_type: str
    actor_user_id: str | None
    actor_type: str
    note: str | None
    scheduled_for: datetime | None
    details_json: dict
    created_at: datetime


NewsEditorialDetailResponse.model_rebuild()



class RBACAssignRolesRequest(BaseModel):
    roles: list[str] = Field(min_length=1, max_length=20)
    primary_role: str
    expires_at: datetime | None = None


class RBACRoleAssignmentResponse(BaseModel):
    id: str
    role_slug: str
    display_name: str
    is_active: bool
    granted_by_user_id: str | None
    created_at: datetime
    expires_at: datetime | None
    revoked_at: datetime | None


class RBACUserRoleUpdateResponse(BaseModel):
    user_id: str
    primary_role: str
    roles: list[str]
    message: str



class NewsSearchItemResponse(BaseModel):
    id: str
    slug: str
    title: str
    subtitle: str | None
    summary: str
    category_id: str | None
    content_type: str
    tags: list[NewsTagResponse] = Field(default_factory=list)
    published_at: datetime
    version_number: int


class NewsSearchSuggestionResponse(BaseModel):
    title: str
    slug: str
    category_id: str | None
    published_at: datetime


class NewsAdminSearchItemResponse(BaseModel):
    id: str
    slug: str
    title: str
    status: str
    category_id: str | None
    author_user_id: str
    content_type: str
    tags: list[NewsTagResponse] = Field(default_factory=list)
    current_version_number: int
    published_version_number: int | None
    updated_at: datetime


class NewsAdminSearchResponse(BaseModel):
    items: list[NewsAdminSearchItemResponse]
    total: int
    page: int
    page_size: int
    page_count: int


class NewsSitemapItemResponse(BaseModel):
    slug: str
    published_at: datetime


class NewsSearchResponse(BaseModel):
    items: list[NewsSearchItemResponse]
    total: int
    page: int
    page_size: int
    page_count: int
    suggestions: list[str] = Field(default_factory=list)


class NewsArchiveBucketResponse(BaseModel):
    year: int
    month: int
    article_count: int



class SavedNewsItemResponse(BaseModel):
    id: str
    slug: str
    title: str
    subtitle: str | None
    summary: str
    category_id: str | None
    published_at: datetime
    version_number: int
    saved_at: datetime


class SavedNewsStatusResponse(BaseModel):
    saved: bool
    saved_at: datetime | None = None
    message: str



class NewsPublicNoticeResponse(BaseModel):
    slug: str
    notice_type: str
    message: str
    notice_at: datetime
    public_version_number: int | None

class NewsPublicTimelineEventResponse(BaseModel):
    event_type: Literal["published", "correction_published", "unpublished", "retracted"]
    label: str
    message: str
    occurred_at: datetime


class NewsPublicTimelineResponse(BaseModel):
    slug: str
    items: list[NewsPublicTimelineEventResponse] = Field(default_factory=list)




class NewsAssignmentCreate(BaseModel):
    assigned_to_user_id: str = Field(min_length=1, max_length=36)
    assignment_type: Literal[
        "reporting", "editing", "copy_edit", "fact_check", "legal_review", "publication"
    ]
    priority: Literal["low", "normal", "high", "urgent"] = "normal"
    due_at: datetime | None = None
    note: str | None = Field(default=None, max_length=5000)


class NewsAssignmentStatusUpdate(BaseModel):
    status: Literal[
        "accepted", "in_progress", "blocked", "completed", "cancelled"
    ]
    note: str | None = Field(default=None, max_length=5000)


class NewsAssignmentResponse(BaseModel):
    id: str
    article_id: str
    article_slug: str
    article_title: str
    assigned_to_user_id: str
    assigned_to_email: EmailStr
    assigned_by_user_id: str
    assigned_by_email: EmailStr
    assignment_type: str
    status: str
    priority: str
    due_at: datetime | None
    note: str | None
    created_at: datetime
    updated_at: datetime
    completed_at: datetime | None


class NewsAssignmentEventResponse(BaseModel):
    id: str
    assignment_id: str
    actor_user_id: str | None
    event_type: str
    from_status: str | None
    to_status: str | None
    note: str | None
    details_json: dict
    created_at: datetime


class NewsAssignmentStaffCandidate(BaseModel):
    id: str
    email: EmailStr
    roles: list[str]



class NewsAssignmentArticleOption(BaseModel):
    id: str
    slug: str
    title: str
    status: str
    current_version_number: int
    published_version_number: int | None


class UserNotificationResponse(BaseModel):
    id: str
    actor_user_id: str | None
    actor_email: EmailStr | None
    notification_type: str
    title: str
    message: str
    resource_type: str
    resource_id: str
    action_url: str
    is_read: bool
    read_at: datetime | None
    created_at: datetime


class UserNotificationListResponse(BaseModel):
    items: list[UserNotificationResponse]
    unread_count: int
    limit: int
    offset: int


class UserNotificationActionResponse(BaseModel):
    updated_count: int
    message: str






class StaffMessageThreadCreateRequest(BaseModel):
    member_user_ids: list[str] = Field(min_length=1, max_length=19)
    article_slug: str | None = Field(default=None, min_length=1, max_length=160)
    title: str | None = Field(default=None, min_length=2, max_length=180)


class StaffMessageCreateRequest(BaseModel):
    body: str = Field(min_length=1, max_length=5000)


class StaffMessageMemberResponse(BaseModel):
    user_id: str
    email: EmailStr
    role: str


class StaffMessageThreadResponse(BaseModel):
    id: str
    thread_type: Literal["direct", "story"]
    title: str
    article_slug: str | None
    member_count: int
    unread_count: int
    last_message_preview: str | None
    last_message_at: datetime | None
    created_at: datetime
    updated_at: datetime


class StaffMessageResponse(BaseModel):
    id: str
    sender_user_id: str
    sender_email: EmailStr
    body: str
    created_at: datetime


class StaffMessageListResponse(BaseModel):
    thread_id: str
    items: list[StaffMessageResponse]
    limit: int
    offset: int


class StaffDirectoryCandidate(BaseModel):
    id: str
    email: EmailStr
    role: str


class NotificationDigestManualReviewRequest(BaseModel):
    resolution: Literal["confirmed_sent", "confirmed_not_sent"]
    reason: str = Field(min_length=20, max_length=1200)


class NotificationPreferencesResponse(BaseModel):
    assignment_notifications: bool
    feedback_notifications: bool
    message_notifications: bool
    breaking_news_notifications: bool
    comment_notifications: bool
    daily_digest_notifications: bool
    updated_at: datetime


class NotificationPreferencesUpdateRequest(BaseModel):
    assignment_notifications: bool | None = None
    feedback_notifications: bool | None = None
    message_notifications: bool | None = None
    breaking_news_notifications: bool | None = None
    comment_notifications: bool | None = None
    daily_digest_notifications: bool | None = None


class NewsletterCampaignCreateRequest(BaseModel):
    name: str = Field(min_length=2, max_length=180)
    subject: str = Field(min_length=2, max_length=240)
    introduction: str = Field(min_length=2, max_length=10000)
    campaign_type: Literal["daily_digest", "selected_stories", "custom"]
    cadence: Literal["once", "daily"] = "once"
    article_slugs: list[str] = Field(default_factory=list, max_length=20)


class NewsletterCampaignUpdateRequest(BaseModel):
    name: str | None = Field(default=None, min_length=2, max_length=180)
    subject: str | None = Field(default=None, min_length=2, max_length=240)
    introduction: str | None = Field(default=None, min_length=2, max_length=10000)
    campaign_type: Literal["daily_digest", "selected_stories", "custom"] | None = None
    cadence: Literal["once", "daily"] | None = None
    article_slugs: list[str] | None = Field(default=None, max_length=20)


class NewsletterCampaignScheduleRequest(BaseModel):
    scheduled_at: datetime


class NewsletterDeliveryResolveRequest(BaseModel):
    decision: Literal["mark_sent", "confirm_not_sent_retry"]
    reason: str = Field(min_length=10, max_length=500)


class NewsletterCampaignDeliveryResponse(BaseModel):
    id: str
    subscription_id: str
    period_key: str
    status: Literal["pending", "sending", "sent", "failed", "delivery_unknown"]
    attempt_count: int
    next_attempt_at: datetime | None
    lease_until: datetime | None
    sent_at: datetime | None
    last_error_code: str | None
    updated_at: datetime


class NewsletterCampaignResponse(BaseModel):
    id: str
    name: str
    subject: str
    introduction: str
    campaign_type: Literal["daily_digest", "selected_stories", "custom"]
    cadence: Literal["once", "daily"]
    article_slugs: list[str]
    status: Literal["draft", "scheduled", "sending", "sent", "failed", "needs_review", "cancelled"]
    scheduled_at: datetime | None
    next_run_at: datetime | None
    last_sent_at: datetime | None
    recipient_count: int
    sent_count: int
    failed_count: int
    delivery_unknown_count: int
    created_at: datetime



class NewsletterSubscribeRequest(BaseModel):
    email: EmailStr
    consent: bool = Field(description="Explicit consent to receive the newspaper newsletter")


class NewsletterTokenRequest(BaseModel):
    token: str = Field(min_length=32, max_length=256)


class NewsletterMessageResponse(BaseModel):
    message: str


BreakingNewsPriority = Literal["normal", "important", "urgent", "critical"]


class BreakingNewsCreate(BaseModel):
    article_id: str
    priority: BreakingNewsPriority = "urgent"
    starts_at: datetime | None = None
    ends_at: datetime | None = None
    internal_note: str | None = Field(default=None, max_length=500)


class BreakingNewsUpdate(BaseModel):
    priority: BreakingNewsPriority | None = None
    starts_at: datetime | None = None
    ends_at: datetime | None = None
    is_active: bool | None = None
    internal_note: str | None = Field(default=None, max_length=500)


class BreakingNewsAdminResponse(BaseModel):
    id: str
    article_id: str
    article_slug: str
    article_title: str
    priority: str
    is_active: bool
    starts_at: datetime
    ends_at: datetime | None
    internal_note: str | None
    created_at: datetime
    updated_at: datetime


class BreakingNewsPublicItem(BaseModel):
    id: str
    slug: str
    title: str
    summary: str
    priority: str
    starts_at: datetime
    ends_at: datetime | None
    published_at: datetime



class BreakingNewsEventResponse(BaseModel):
    id: str
    breaking_news_item_id: str | None
    article_id: str | None
    actor_user_id: str | None
    actor_email: EmailStr | None
    event_type: Literal["created", "updated", "deactivated"]
    before_state: dict | None
    after_state: dict | None
    reason: str | None
    created_at: datetime



ReaderFeedbackType = Literal["correction", "complaint"]
ReaderFeedbackStatus = Literal["received", "triaged", "in_review", "resolved", "rejected"]


class ReaderFeedbackCreateRequest(BaseModel):
    feedback_type: ReaderFeedbackType
    article_slug: str | None = Field(default=None, min_length=1, max_length=160)
    title: str = Field(min_length=5, max_length=200)
    message: str = Field(min_length=30, max_length=10000)
    contact_email: EmailStr | None = None
    contact_consent: bool = False


class ReaderFeedbackCreatedResponse(BaseModel):
    tracking_code: str
    status: ReaderFeedbackStatus
    received_at: datetime
    message: str


class ReaderFeedbackTrackRequest(BaseModel):
    tracking_code: str = Field(min_length=36, max_length=128)


class ReaderFeedbackPublicEvent(BaseModel):
    status: ReaderFeedbackStatus
    message: str
    created_at: datetime


class ReaderFeedbackStatusResponse(BaseModel):
    feedback_type: ReaderFeedbackType
    article_slug: str | None
    status: ReaderFeedbackStatus
    received_at: datetime
    updated_at: datetime
    public_resolution: str | None
    history: list[ReaderFeedbackPublicEvent]


class ReaderFeedbackUpdateRequest(BaseModel):
    status: ReaderFeedbackStatus | None = None
    assigned_to_user_id: str | None = None
    public_message: str | None = Field(default=None, max_length=1200)
    internal_note: str | None = Field(default=None, max_length=5000)
    public_resolution: str | None = Field(default=None, max_length=3000)


class ReaderFeedbackAdminEvent(BaseModel):
    id: str
    actor_user_id: str | None
    event_type: str
    from_status: ReaderFeedbackStatus | None
    to_status: ReaderFeedbackStatus | None
    public_message: str | None
    internal_note: str | None
    created_at: datetime


class ReaderFeedbackAdminResponse(BaseModel):
    id: str
    feedback_type: ReaderFeedbackType
    article_id: str | None
    article_slug: str | None
    title: str
    message: str
    contact_email: EmailStr | None
    status: ReaderFeedbackStatus
    assigned_to_user_id: str | None
    assigned_to_email: EmailStr | None
    public_resolution: str | None
    created_at: datetime
    updated_at: datetime
    resolved_at: datetime | None
    history: list[ReaderFeedbackAdminEvent]


class ReaderFeedbackListResponse(BaseModel):
    items: list[ReaderFeedbackAdminResponse]
    total: int
    limit: int
    offset: int


class ReaderFeedbackStaffCandidate(BaseModel):
    id: str
    email: EmailStr


class ReporterPerformanceMetric(BaseModel):
    user_id: str
    display_name: str
    articles_created: int
    articles_published: int
    corrected_published_articles: int
    versions_created: int
    average_hours_to_publish: float | None
    assignments_created: int
    assignments_completed_in_window: int
    assignments_overdue: int


class NewsSectionPerformanceMetric(BaseModel):
    category_id: str | None
    category_name: str
    articles_created: int
    articles_published: int
    corrected_published_articles: int
    versions_created: int
    average_hours_to_publish: float | None


class EditorialPerformanceKPI(BaseModel):
    articles_created: int
    articles_published: int
    published_articles_retracted: int
    corrected_published_articles: int
    correction_rate: float | None
    versions_created: int
    average_versions_per_article: float | None
    average_hours_to_publish: float | None
    scheduled_articles_published: int
    scheduled_publish_late: int
    scheduled_on_time_rate: float | None
    average_schedule_delay_hours: float | None
    assignments_created: int
    assignments_completed_in_window: int
    assignments_cancelled_in_window: int
    assignments_overdue_now: int
    assignment_completion_rate: float | None
    average_assignment_completion_hours: float | None


class AssignmentStaffPerformanceMetric(BaseModel):
    user_id: str
    display_name: str
    assignments_created: int
    assignments_completed_in_window: int
    assignments_overdue_now: int
    average_completion_hours: float | None


class AIAgentPerformanceMetric(BaseModel):
    agent_slug: str
    display_name: str
    tasks_total: int
    tasks_queued: int
    tasks_running: int
    tasks_completed: int
    tasks_failed: int
    tasks_cancelled: int
    success_rate: float | None
    average_attempts: float | None
    tasks_requiring_human_review: int
    provider_attempts: int
    input_tokens: int
    output_tokens: int
    estimated_cost_usd: float
    average_latency_ms: float | None


class AITaskTypePerformanceMetric(BaseModel):
    task_type: str
    provider_attempts: int
    successful_attempts: int
    failed_attempts: int
    input_tokens: int
    output_tokens: int
    estimated_cost_usd: float
    average_latency_ms: float | None


class AIPerformanceKPI(BaseModel):
    tasks_total: int
    tasks_queued: int
    tasks_running: int
    tasks_completed: int
    tasks_failed: int
    tasks_cancelled: int
    task_success_rate: float | None
    average_attempts_per_task: float | None
    tasks_requiring_human_review: int
    provider_attempts: int
    successful_provider_attempts: int
    failed_provider_attempts: int
    input_tokens: int
    output_tokens: int
    estimated_cost_usd: float
    average_latency_ms: float | None
    by_agent: list[AIAgentPerformanceMetric] = Field(default_factory=list)
    by_task_type: list[AITaskTypePerformanceMetric] = Field(default_factory=list)


class EditorialPerformanceSummary(BaseModel):
    window_days: int
    window_start: datetime
    generated_at: datetime
    editorial: EditorialPerformanceKPI
    reporters: list[ReporterPerformanceMetric] = Field(default_factory=list)
    sections: list[NewsSectionPerformanceMetric] = Field(default_factory=list)
    assignments_by_staff: list[AssignmentStaffPerformanceMetric] = Field(default_factory=list)
    ai: AIPerformanceKPI



class EditorialPerformanceSnapshotListItem(BaseModel):
    id: str
    window_days: int
    window_start: datetime
    generated_at: datetime
    created_by_user_id: str | None
    metrics_digest: str
    created_at: datetime


class EditorialPerformanceSnapshotResponse(EditorialPerformanceSnapshotListItem):
    metrics: EditorialPerformanceSummary



class EditorialPerformanceMetricDelta(BaseModel):
    metric: str
    baseline_value: float
    comparison_value: float
    absolute_change: float
    percent_change: float | None


class EditorialPerformanceSnapshotComparisonResponse(BaseModel):
    baseline: EditorialPerformanceSnapshotListItem
    comparison: EditorialPerformanceSnapshotListItem
    metrics: list[EditorialPerformanceMetricDelta] = Field(default_factory=list)

