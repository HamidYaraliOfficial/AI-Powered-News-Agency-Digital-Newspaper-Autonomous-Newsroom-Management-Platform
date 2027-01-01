from datetime import datetime, timezone
from decimal import Decimal
from uuid import uuid4

from sqlalchemy import (
    BigInteger, Boolean, CheckConstraint, Column, DateTime, ForeignKey, ForeignKeyConstraint,
    Index, Integer, JSON, Numeric, String, Table, Text, UniqueConstraint, text,
)
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column, relationship


def utc_now() -> datetime:
    return datetime.now(timezone.utc)


class Base(DeclarativeBase):
    pass


news_version_tags = Table(
    "news_version_tags",
    Base.metadata,
    Column("version_id", String(36), ForeignKey("news_versions.id", ondelete="CASCADE"), primary_key=True),
    Column("tag_id", String(36), ForeignKey("news_tags.id", ondelete="CASCADE"), primary_key=True),
)


class NewsTag(Base):
    __tablename__ = "news_tags"
    __table_args__ = (
        UniqueConstraint("slug", name="uq_news_tags_slug"),
        Index("ix_news_tags_name", "name"),
    )

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=lambda: str(uuid4()))
    name: Mapped[str] = mapped_column(String(60), nullable=False)
    slug: Mapped[str] = mapped_column(String(80), nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now, nullable=False)

    versions: Mapped[list["NewsVersion"]] = relationship(
        secondary=news_version_tags,
        back_populates="tags",
    )


class User(Base):
    __tablename__ = "users"
    __table_args__ = (
        CheckConstraint("login_failed_attempts >= 0", name="ck_users_login_failed_attempts"),
    )

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=lambda: str(uuid4()))
    email: Mapped[str] = mapped_column(String(320), unique=True, index=True, nullable=False)
    password_hash: Mapped[str] = mapped_column(String(512), nullable=False)
    role: Mapped[str] = mapped_column(String(64), default="reader", nullable=False)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    login_failed_attempts: Mapped[int] = mapped_column(Integer, default=0, server_default="0", nullable=False)
    login_locked_until: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    login_last_failed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    email_verified: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    mfa_enabled: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    mfa_secret_ciphertext: Mapped[str | None] = mapped_column(Text, nullable=True)
    mfa_last_counter: Mapped[int | None] = mapped_column(nullable=True)
    mfa_pending_secret_ciphertext: Mapped[str | None] = mapped_column(Text, nullable=True)
    mfa_pending_created_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now, nullable=False)

    sessions: Mapped[list["RefreshSession"]] = relationship(
        back_populates="user", cascade="all, delete-orphan"
    )





class ReporterProfile(Base):
    __tablename__ = "reporter_profiles"
    __table_args__ = (
        UniqueConstraint("user_id", name="uq_reporter_profiles_user_id"),
        UniqueConstraint("slug", name="uq_reporter_profiles_slug"),
        Index("ix_reporter_profiles_public_slug", "is_public", "slug"),
    )

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=lambda: str(uuid4()))
    user_id: Mapped[str] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"), nullable=False
    )
    slug: Mapped[str] = mapped_column(String(160), nullable=False)
    display_name: Mapped[str] = mapped_column(String(180), nullable=False)
    job_title: Mapped[str | None] = mapped_column(String(120), nullable=True)
    expertise: Mapped[list[str]] = mapped_column(JSON, default=list, nullable=False)
    biography: Mapped[str | None] = mapped_column(Text, nullable=True)
    image_url: Mapped[str | None] = mapped_column(String(2048), nullable=True)
    is_public: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now, nullable=False)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utc_now, onupdate=utc_now, nullable=False
    )

    user: Mapped["User"] = relationship()


class Role(Base):
    __tablename__ = "roles"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=lambda: str(uuid4()))
    slug: Mapped[str] = mapped_column(String(64), unique=True, index=True, nullable=False)
    display_name: Mapped[str] = mapped_column(String(120), nullable=False)
    description: Mapped[str] = mapped_column(String(500), nullable=False)
    is_system: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now, nullable=False)


class Permission(Base):
    __tablename__ = "permissions"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=lambda: str(uuid4()))
    slug: Mapped[str] = mapped_column(String(120), unique=True, index=True, nullable=False)
    resource: Mapped[str] = mapped_column(String(64), nullable=False)
    action: Mapped[str] = mapped_column(String(64), nullable=False)
    description: Mapped[str] = mapped_column(String(500), nullable=False)


class RolePermission(Base):
    __tablename__ = "role_permissions"
    __table_args__ = (
        Index("ix_role_permissions_role_permission", "role_id", "permission_id", unique=True),
    )

    role_id: Mapped[str] = mapped_column(ForeignKey("roles.id", ondelete="CASCADE"), primary_key=True)
    permission_id: Mapped[str] = mapped_column(ForeignKey("permissions.id", ondelete="CASCADE"), primary_key=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now, nullable=False)


class UserRole(Base):
    __tablename__ = "user_roles"
    __table_args__ = (
        UniqueConstraint("user_id", "role_id", name="uq_user_roles_user_role"),
        Index("ix_user_roles_user_active", "user_id", "revoked_at", "expires_at"),
    )

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=lambda: str(uuid4()))
    user_id: Mapped[str] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), nullable=False)
    role_id: Mapped[str] = mapped_column(ForeignKey("roles.id", ondelete="RESTRICT"), nullable=False)
    granted_by_user_id: Mapped[str | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now, nullable=False)
    expires_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    revoked_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)


class StaffInvitation(Base):
    __tablename__ = "staff_invitations"
    __table_args__ = (
        UniqueConstraint("token_digest", name="uq_staff_invitations_token_digest"),
        CheckConstraint(
            "delivery_status IN ('sending', 'sent', 'failed', 'unknown')",
            name="ck_staff_invitations_delivery_status",
        ),
        Index("ix_staff_invitations_email_created", "email", "created_at"),
        Index("ix_staff_invitations_pending_expiry", "accepted_at", "revoked_at", "expires_at"),
        Index(
            "uq_staff_invites_one_open_per_email",
            "email",
            unique=True,
            postgresql_where=text("accepted_at IS NULL AND revoked_at IS NULL"),
            sqlite_where=text("accepted_at IS NULL AND revoked_at IS NULL"),
        ),
    )

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=lambda: str(uuid4()))
    email: Mapped[str] = mapped_column(String(320), index=True, nullable=False)
    role_id: Mapped[str] = mapped_column(ForeignKey("roles.id", ondelete="RESTRICT"), nullable=False)
    token_digest: Mapped[str] = mapped_column(String(64), nullable=False)
    created_by_user_id: Mapped[str | None] = mapped_column(
        ForeignKey("users.id", ondelete="SET NULL"), nullable=True
    )
    accepted_by_user_id: Mapped[str | None] = mapped_column(
        ForeignKey("users.id", ondelete="SET NULL"), nullable=True
    )
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now, nullable=False)
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    accepted_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    revoked_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    revoke_reason: Mapped[str | None] = mapped_column(String(1200), nullable=True)
    delivery_status: Mapped[str] = mapped_column(String(12), default="sending", nullable=False)
    delivery_updated_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)

    role: Mapped["Role"] = relationship()


class RefreshSession(Base):
    __tablename__ = "refresh_sessions"
    __table_args__ = (
        Index("ix_refresh_sessions_family_active", "family_id", "revoked_at"),
    )

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=lambda: str(uuid4()))
    user_id: Mapped[str] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)
    family_id: Mapped[str] = mapped_column(String(36), index=True, nullable=False)
    token_hash: Mapped[str] = mapped_column(String(64), unique=True, nullable=False)
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now, nullable=False)
    revoked_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    replaced_by_id: Mapped[str | None] = mapped_column(String(36), nullable=True)

    user: Mapped[User] = relationship(back_populates="sessions")


class NewsCategory(Base):
    __tablename__ = "news_categories"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=lambda: str(uuid4()))
    name: Mapped[str] = mapped_column(String(120), nullable=False)
    slug: Mapped[str] = mapped_column(String(160), unique=True, index=True, nullable=False)
    description: Mapped[str | None] = mapped_column(String(500), nullable=True)
    parent_id: Mapped[str | None] = mapped_column(
        ForeignKey("news_categories.id", ondelete="SET NULL"), index=True, nullable=True
    )
    image_url: Mapped[str | None] = mapped_column(String(2048), nullable=True)
    responsible_user_id: Mapped[str | None] = mapped_column(
        ForeignKey("users.id", ondelete="SET NULL"), index=True, nullable=True
    )
    seo_title: Mapped[str | None] = mapped_column(String(180), nullable=True)
    seo_description: Mapped[str | None] = mapped_column(String(320), nullable=True)
    display_order: Mapped[int] = mapped_column(default=0, nullable=False)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now, nullable=False)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now, onupdate=utc_now, nullable=False)

    articles: Mapped[list["NewsArticle"]] = relationship(back_populates="category")
    parent: Mapped["NewsCategory | None"] = relationship(
        remote_side="NewsCategory.id", back_populates="children"
    )
    children: Mapped[list["NewsCategory"]] = relationship(back_populates="parent")
    responsible_user: Mapped["User | None"] = relationship()


class NewsArticle(Base):
    __tablename__ = "news_articles"
    __table_args__ = (
        Index("ix_news_articles_status_created", "status", "created_at"),
        CheckConstraint(
            "risk_level IN ('routine', 'sensitive', 'high')",
            name="ck_news_article_risk_level",
        ),
    )

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=lambda: str(uuid4()))
    slug: Mapped[str] = mapped_column(String(160), unique=True, index=True, nullable=False)
    title: Mapped[str] = mapped_column(String(300), nullable=False)
    subtitle: Mapped[str | None] = mapped_column(String(500), nullable=True)
    summary: Mapped[str] = mapped_column(Text, nullable=False)
    body: Mapped[str] = mapped_column(Text, nullable=False)
    category_id: Mapped[str | None] = mapped_column(ForeignKey("news_categories.id", ondelete="SET NULL"), index=True, nullable=True)
    author_user_id: Mapped[str] = mapped_column(ForeignKey("users.id", ondelete="RESTRICT"), index=True, nullable=False)
    status: Mapped[str] = mapped_column(String(32), default="draft", index=True, nullable=False)
    risk_level: Mapped[str] = mapped_column(String(16), default="routine", nullable=False)
    risk_assessment_note: Mapped[str | None] = mapped_column(Text, nullable=True)
    current_version_number: Mapped[int] = mapped_column(default=1, nullable=False)
    published_version_number: Mapped[int | None] = mapped_column(nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now, nullable=False)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now, onupdate=utc_now, nullable=False)
    published_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    scheduled_publish_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    scheduled_by_user_id: Mapped[str | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"), nullable=True)
    retracted_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    retraction_note: Mapped[str | None] = mapped_column(Text, nullable=True)

    category: Mapped["NewsCategory | None"] = relationship(back_populates="articles")
    versions: Mapped[list["NewsVersion"]] = relationship(
        back_populates="article",
        cascade="all, delete-orphan",
        order_by="NewsVersion.version_number",
    )
    approvals: Mapped[list["NewsApproval"]] = relationship(
        back_populates="article",
        cascade="all, delete-orphan",
        order_by="NewsApproval.created_at",
    )
    sources: Mapped[list["NewsSource"]] = relationship(
        back_populates="article",
        cascade="all, delete-orphan",
        order_by="NewsSource.created_at",
    )


class HomepageSettings(Base):
    __tablename__ = "homepage_settings"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=lambda: "default")
    theme: Mapped[str] = mapped_column(String(32), default="editorial", nullable=False)
    updated_by_user_id: Mapped[str | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"), nullable=True)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now, onupdate=utc_now, nullable=False)


class HomepageSection(Base):
    __tablename__ = "homepage_sections"
    __table_args__ = (
        UniqueConstraint("section_key", name="uq_homepage_section_key"),
        CheckConstraint("section_type IN ('lead', 'breaking', 'featured', 'latest', 'category', 'custom')", name="ck_homepage_section_type"),
        CheckConstraint("theme IN ('editorial', 'compact', 'image-led')", name="ck_homepage_section_theme"),
        CheckConstraint("breaking_priority IN ('normal', 'important', 'urgent', 'critical')", name="ck_homepage_section_breaking_priority"),
        CheckConstraint("story_limit >= 1 AND story_limit <= 30", name="ck_homepage_section_story_limit"),
        Index("ix_homepage_sections_visible_order", "is_visible", "display_order"),
    )

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=lambda: str(uuid4()))
    section_key: Mapped[str] = mapped_column(String(80), nullable=False)
    title: Mapped[str] = mapped_column(String(160), nullable=False)
    section_type: Mapped[str] = mapped_column(String(16), nullable=False)
    category_id: Mapped[str | None] = mapped_column(ForeignKey("news_categories.id", ondelete="SET NULL"), index=True, nullable=True)
    selected_article_ids: Mapped[list[str]] = mapped_column(JSON, default=list, nullable=False)
    display_order: Mapped[int] = mapped_column(default=0, nullable=False)
    story_limit: Mapped[int] = mapped_column(default=4, nullable=False)
    is_visible: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    starts_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    ends_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    theme: Mapped[str] = mapped_column(String(16), default="editorial", nullable=False)
    breaking_priority: Mapped[str] = mapped_column(String(16), default="normal", nullable=False)
    created_by_user_id: Mapped[str | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"), nullable=True)
    updated_by_user_id: Mapped[str | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now, nullable=False)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now, onupdate=utc_now, nullable=False)


class NewsVersion(Base):
    __tablename__ = "news_versions"
    __table_args__ = (
        UniqueConstraint("article_id", "version_number", name="uq_news_version_number"),
        CheckConstraint("version_number > 0", name="ck_news_version_positive"),
        CheckConstraint(
            "content_type IN ('news', 'report', 'analysis', 'opinion', 'interview', 'feature', 'investigative', 'photo_gallery', 'video', 'podcast', 'announcement', 'newsletter')",
            name="ck_news_versions_content_type",
        ),
    )

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=lambda: str(uuid4()))
    article_id: Mapped[str] = mapped_column(ForeignKey("news_articles.id", ondelete="CASCADE"), index=True, nullable=False)
    version_number: Mapped[int] = mapped_column(nullable=False)
    title: Mapped[str] = mapped_column(String(300), nullable=False)
    subtitle: Mapped[str | None] = mapped_column(String(500), nullable=True)
    summary: Mapped[str] = mapped_column(Text, nullable=False)
    body: Mapped[str] = mapped_column(Text, nullable=False)
    content_type: Mapped[str] = mapped_column(String(32), default="news", nullable=False)
    edit_note: Mapped[str | None] = mapped_column(String(500), nullable=True)
    created_by_user_id: Mapped[str] = mapped_column(ForeignKey("users.id", ondelete="RESTRICT"), index=True, nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now, nullable=False)

    article: Mapped["NewsArticle"] = relationship(back_populates="versions")
    tags: Mapped[list["NewsTag"]] = relationship(
        secondary=news_version_tags,
        back_populates="versions",
    )


class NewsApproval(Base):
    __tablename__ = "news_approvals"
    __table_args__ = (
        ForeignKeyConstraint(
            ["article_id", "version_number"],
            ["news_versions.article_id", "news_versions.version_number"],
            ondelete="CASCADE",
        ),
        CheckConstraint(
            "decision IN ('approved', 'revision_required', 'rejected')",
            name="ck_news_approval_decision",
        ),
        Index("ix_news_approvals_article_version", "article_id", "version_number"),
    )

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=lambda: str(uuid4()))
    article_id: Mapped[str] = mapped_column(ForeignKey("news_articles.id", ondelete="CASCADE"), nullable=False)
    version_number: Mapped[int] = mapped_column(nullable=False)
    approver_user_id: Mapped[str] = mapped_column(ForeignKey("users.id", ondelete="RESTRICT"), index=True, nullable=False)
    decision: Mapped[str] = mapped_column(String(32), nullable=False)
    note: Mapped[str | None] = mapped_column(Text, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now, nullable=False)

    article: Mapped["NewsArticle"] = relationship(back_populates="approvals")


class NewsSource(Base):
    __tablename__ = "news_sources"
    __table_args__ = (
        ForeignKeyConstraint(
            ["article_id", "version_number"],
            ["news_versions.article_id", "news_versions.version_number"],
            ondelete="CASCADE",
            name="fk_news_sources_article_version",
        ),
        CheckConstraint(
            "confidentiality_level IN ('public', 'confidential', 'anonymous')",
            name="ck_news_source_confidentiality",
        ),
        CheckConstraint(
            "lifecycle_status IN ('active', 'disputed', 'unavailable', 'archived', 'superseded')",
            name="ck_news_source_lifecycle",
        ),
        Index("ix_news_sources_article_version", "article_id", "version_number"),
    )

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=lambda: str(uuid4()))
    article_id: Mapped[str] = mapped_column(ForeignKey("news_articles.id", ondelete="CASCADE"), index=True, nullable=False)
    version_number: Mapped[int] = mapped_column(nullable=False)
    title: Mapped[str] = mapped_column(String(250), nullable=False)
    url: Mapped[str] = mapped_column(String(2048), nullable=False)
    source_type: Mapped[str] = mapped_column(String(40), default="other", nullable=False)
    confidentiality_level: Mapped[str] = mapped_column(String(16), default="public", nullable=False)
    lifecycle_status: Mapped[str] = mapped_column(String(16), default="active", nullable=False)
    note: Mapped[str | None] = mapped_column(Text, nullable=True)
    created_by_user_id: Mapped[str] = mapped_column(ForeignKey("users.id", ondelete="RESTRICT"), index=True, nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now, nullable=False)

    article: Mapped["NewsArticle"] = relationship(back_populates="sources")


class NewsSourceReview(Base):
    __tablename__ = "news_source_reviews"
    __table_args__ = (
        CheckConstraint(
            "decision IN ('verified', 'disputed', 'needs_more_evidence', 'unavailable')",
            name="ck_news_source_review_decision",
        ),
        CheckConstraint(
            "review_method IN ('primary_document', 'official_record', 'direct_contact', 'cross_source_corroboration', 'archived_copy', 'other')",
            name="ck_news_source_review_method",
        ),
        Index("ix_news_source_reviews_source_created", "source_id", "created_at"),
        Index("ix_news_source_reviews_article_version", "article_id", "version_number"),
    )

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=lambda: str(uuid4()))
    source_id: Mapped[str] = mapped_column(ForeignKey("news_sources.id", ondelete="CASCADE"), index=True, nullable=False)
    article_id: Mapped[str] = mapped_column(ForeignKey("news_articles.id", ondelete="CASCADE"), index=True, nullable=False)
    version_number: Mapped[int] = mapped_column(nullable=False)
    reviewer_user_id: Mapped[str] = mapped_column(ForeignKey("users.id", ondelete="RESTRICT"), index=True, nullable=False)
    decision: Mapped[str] = mapped_column(String(32), nullable=False)
    review_method: Mapped[str] = mapped_column(String(40), nullable=False)
    evidence_note: Mapped[str] = mapped_column(Text, nullable=False)
    evidence_digest: Mapped[str | None] = mapped_column(String(64), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now, nullable=False)


class NewsTip(Base):
    __tablename__ = "news_tips"
    __table_args__ = (
        CheckConstraint(
            "status IN ('received', 'initial_review', 'assigned', 'under_investigation', "
            "'more_information_required', 'accepted', 'rejected', 'closed')",
            name="ck_news_tip_status",
        ),
        Index("ix_news_tips_status_created", "status", "created_at"),
    )

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=lambda: str(uuid4()))
    tracking_digest: Mapped[str] = mapped_column(String(64), unique=True, index=True, nullable=False)
    reporter_name_ciphertext: Mapped[str | None] = mapped_column(Text, nullable=True)
    contact_email_ciphertext: Mapped[str | None] = mapped_column(Text, nullable=True)
    title_ciphertext: Mapped[str] = mapped_column(Text, nullable=False)
    description_ciphertext: Mapped[str] = mapped_column(Text, nullable=False)
    category: Mapped[str | None] = mapped_column(String(120), nullable=True)
    event_location_ciphertext: Mapped[str | None] = mapped_column(Text, nullable=True)
    occurred_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    confidentiality: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    consent_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now, nullable=False)
    status: Mapped[str] = mapped_column(String(40), default="received", index=True, nullable=False)
    public_note: Mapped[str | None] = mapped_column(String(1000), nullable=True)
    internal_note: Mapped[str | None] = mapped_column(Text, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now, nullable=False)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now, onupdate=utc_now, nullable=False)



class AuditEvent(Base):
    __tablename__ = "audit_events"
    __table_args__ = (
        Index("ix_audit_events_actor_created", "actor_user_id", "created_at"),
        Index("ix_audit_events_resource", "resource_type", "resource_id"),
        Index("ix_audit_events_action_created", "action", "created_at"),
        CheckConstraint(
            "actor_type IN ('user', 'anonymous', 'system')",
            name="ck_audit_event_actor_type",
        ),
        CheckConstraint(
            "outcome IN ('success', 'failure', 'denied')",
            name="ck_audit_event_outcome",
        ),
    )

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=lambda: str(uuid4()))
    actor_user_id: Mapped[str | None] = mapped_column(
        ForeignKey("users.id", ondelete="SET NULL"),
        index=True,
        nullable=True,
    )
    actor_type: Mapped[str] = mapped_column(String(16), default="user", nullable=False)
    action: Mapped[str] = mapped_column(String(120), nullable=False)
    resource_type: Mapped[str] = mapped_column(String(80), nullable=False)
    resource_id: Mapped[str | None] = mapped_column(String(36), nullable=True)
    outcome: Mapped[str] = mapped_column(String(16), default="success", nullable=False)
    metadata_json: Mapped[dict] = mapped_column(JSON, default=dict, nullable=False)
    request_id: Mapped[str | None] = mapped_column(String(64), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now, nullable=False)



class AuthActionToken(Base):
    __tablename__ = "auth_action_tokens"
    __table_args__ = (
        CheckConstraint(
            "purpose IN ('email_verification', 'password_reset')",
            name="ck_auth_action_token_purpose",
        ),
        Index("ix_auth_action_tokens_user_purpose", "user_id", "purpose"),
    )

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=lambda: str(uuid4()))
    user_id: Mapped[str] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True, nullable=False)
    purpose: Mapped[str] = mapped_column(String(32), nullable=False)
    token_digest: Mapped[str] = mapped_column(String(64), unique=True, nullable=False)
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    consumed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now, nullable=False)



class MfaRecoveryCode(Base):
    __tablename__ = "mfa_recovery_codes"
    __table_args__ = (
        Index("ix_mfa_recovery_codes_user_used", "user_id", "used_at"),
    )

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=lambda: str(uuid4()))
    user_id: Mapped[str] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True, nullable=False)
    token_digest: Mapped[str] = mapped_column(String(64), unique=True, nullable=False)
    used_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now, nullable=False)


class MfaLoginChallenge(Base):
    __tablename__ = "mfa_login_challenges"
    __table_args__ = (
        Index("ix_mfa_login_challenges_user_expires", "user_id", "expires_at"),
        CheckConstraint("failed_attempts >= 0", name="ck_mfa_login_challenge_attempts"),
    )

    id: Mapped[str] = mapped_column(String(36), primary_key=True)
    user_id: Mapped[str] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True, nullable=False)
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    failed_attempts: Mapped[int] = mapped_column(default=0, nullable=False)
    consumed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now, nullable=False)



class NewsFactCheck(Base):
    __tablename__ = "news_fact_checks"
    __table_args__ = (
        ForeignKeyConstraint(
            ["article_id", "version_number"],
            ["news_versions.article_id", "news_versions.version_number"],
            ondelete="CASCADE",
        ),
        CheckConstraint(
            "decision IN ('verified', 'revision_required', 'disputed')",
            name="ck_news_fact_check_decision",
        ),
        Index("ix_news_fact_checks_article_version", "article_id", "version_number"),
        Index("ix_news_fact_checks_reviewer_created", "reviewer_user_id", "created_at"),
    )

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=lambda: str(uuid4()))
    article_id: Mapped[str] = mapped_column(ForeignKey("news_articles.id", ondelete="CASCADE"), nullable=False)
    version_number: Mapped[int] = mapped_column(nullable=False)
    reviewer_user_id: Mapped[str] = mapped_column(ForeignKey("users.id", ondelete="RESTRICT"), index=True, nullable=False)
    decision: Mapped[str] = mapped_column(String(32), nullable=False)
    evidence_items: Mapped[list[dict]] = mapped_column(JSON, nullable=False)
    note: Mapped[str | None] = mapped_column(Text, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now, nullable=False)


class NewsLegalReview(Base):
    __tablename__ = "news_legal_reviews"
    __table_args__ = (
        ForeignKeyConstraint(
            ["article_id", "version_number"],
            ["news_versions.article_id", "news_versions.version_number"],
            ondelete="CASCADE",
        ),
        CheckConstraint(
            "decision IN ('cleared', 'revision_required', 'hold')",
            name="ck_news_legal_review_decision",
        ),
        Index("ix_news_legal_reviews_article_version", "article_id", "version_number"),
        Index("ix_news_legal_reviews_reviewer_created", "reviewer_user_id", "created_at"),
    )

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=lambda: str(uuid4()))
    article_id: Mapped[str] = mapped_column(ForeignKey("news_articles.id", ondelete="CASCADE"), nullable=False)
    version_number: Mapped[int] = mapped_column(nullable=False)
    reviewer_user_id: Mapped[str] = mapped_column(ForeignKey("users.id", ondelete="RESTRICT"), index=True, nullable=False)
    decision: Mapped[str] = mapped_column(String(32), nullable=False)
    areas_reviewed: Mapped[list[str]] = mapped_column(JSON, nullable=False)
    rationale: Mapped[str] = mapped_column(Text, nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now, nullable=False)



class AIProvider(Base):
    __tablename__ = "ai_providers"
    __table_args__ = (
        CheckConstraint(
            "provider_type IN ('openai_compatible', 'anthropic', 'gemini', 'ollama')",
            name="ck_ai_provider_type",
        ),
        UniqueConstraint("slug", name="uq_ai_provider_slug"),
    )

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=lambda: str(uuid4()))
    slug: Mapped[str] = mapped_column(String(80), nullable=False)
    display_name: Mapped[str] = mapped_column(String(160), nullable=False)
    provider_type: Mapped[str] = mapped_column(String(32), nullable=False)
    base_url: Mapped[str] = mapped_column(String(500), nullable=False)
    credential_ciphertext: Mapped[str | None] = mapped_column(Text, nullable=True)
    enabled: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    created_by_user_id: Mapped[str] = mapped_column(ForeignKey("users.id", ondelete="RESTRICT"), nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now, nullable=False)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now, onupdate=utc_now, nullable=False)

    models: Mapped[list["AIModel"]] = relationship(back_populates="provider", cascade="all, delete-orphan")


class AIModel(Base):
    __tablename__ = "ai_models"
    __table_args__ = (
        UniqueConstraint("provider_id", "model_key", name="uq_ai_model_provider_key"),
        CheckConstraint(
            "billing_tier IN ('free', 'paid', 'unknown')",
            name="ck_ai_model_billing_tier",
        ),
        CheckConstraint("max_context_tokens > 0", name="ck_ai_model_context_tokens"),
        CheckConstraint("input_cost_per_million IS NULL OR input_cost_per_million >= 0", name="ck_ai_model_input_cost"),
        CheckConstraint("output_cost_per_million IS NULL OR output_cost_per_million >= 0", name="ck_ai_model_output_cost"),
        Index("ix_ai_models_provider_enabled", "provider_id", "enabled"),
    )

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=lambda: str(uuid4()))
    provider_id: Mapped[str] = mapped_column(ForeignKey("ai_providers.id", ondelete="CASCADE"), nullable=False)
    model_key: Mapped[str] = mapped_column(String(200), nullable=False)
    display_name: Mapped[str] = mapped_column(String(200), nullable=False)
    max_context_tokens: Mapped[int] = mapped_column(default=8192, nullable=False)
    capabilities: Mapped[list[str]] = mapped_column(JSON, default=list, nullable=False)
    supported_tasks: Mapped[list[str]] = mapped_column(JSON, default=list, nullable=False)
    billing_tier: Mapped[str] = mapped_column(String(16), default="unknown", nullable=False)
    license_name: Mapped[str | None] = mapped_column(String(200), nullable=True)
    commercial_use_allowed: Mapped[bool | None] = mapped_column(Boolean, nullable=True)
    input_cost_per_million: Mapped[float | None] = mapped_column(Numeric(12, 6), nullable=True)
    output_cost_per_million: Mapped[float | None] = mapped_column(Numeric(12, 6), nullable=True)
    enabled: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now, nullable=False)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now, onupdate=utc_now, nullable=False)

    provider: Mapped["AIProvider"] = relationship(back_populates="models")


class AIGatewayPolicy(Base):
    __tablename__ = "ai_gateway_policies"

    id: Mapped[str] = mapped_column(String(32), primary_key=True, default="default")
    ai_enabled: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    emergency_kill_switch: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    emergency_kill_reason: Mapped[str | None] = mapped_column(Text, nullable=True)
    emergency_kill_triggered_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    emergency_kill_triggered_by_user_id: Mapped[str | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"), nullable=True)
    emergency_kill_recovered_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    emergency_kill_recovered_by_user_id: Mapped[str | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"), nullable=True)
    autonomy_level: Mapped[int] = mapped_column(default=0, nullable=False)
    allow_paid_models: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    daily_request_limit: Mapped[int] = mapped_column(default=500, nullable=False)
    daily_token_limit: Mapped[int] = mapped_column(default=1000000, nullable=False)
    monthly_budget_usd: Mapped[float | None] = mapped_column(Numeric(12, 2), nullable=True)
    max_output_tokens: Mapped[int] = mapped_column(default=4096, nullable=False)
    default_model_id: Mapped[str | None] = mapped_column(ForeignKey("ai_models.id", ondelete="SET NULL"), nullable=True)
    fallback_model_id: Mapped[str | None] = mapped_column(ForeignKey("ai_models.id", ondelete="SET NULL"), nullable=True)
    task_routes: Mapped[dict[str, str]] = mapped_column(JSON, default=dict, nullable=False)
    updated_by_user_id: Mapped[str | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"), nullable=True)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now, onupdate=utc_now, nullable=False)


class AIUsageRecord(Base):
    __tablename__ = "ai_usage_records"
    __table_args__ = (
        CheckConstraint("input_tokens >= 0 AND output_tokens >= 0", name="ck_ai_usage_tokens"),
        Index("ix_ai_usage_created_status", "created_at", "status"),
        Index("ix_ai_usage_task_created", "task_type", "created_at"),
    )

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=lambda: str(uuid4()))
    request_id: Mapped[str] = mapped_column(String(100), index=True, nullable=False)
    actor_user_id: Mapped[str | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"), nullable=True)
    provider_id: Mapped[str | None] = mapped_column(ForeignKey("ai_providers.id", ondelete="SET NULL"), nullable=True)
    model_id: Mapped[str | None] = mapped_column(ForeignKey("ai_models.id", ondelete="SET NULL"), nullable=True)
    task_type: Mapped[str] = mapped_column(String(80), nullable=False)
    status: Mapped[str] = mapped_column(String(24), nullable=False)
    input_tokens: Mapped[int] = mapped_column(default=0, nullable=False)
    output_tokens: Mapped[int] = mapped_column(default=0, nullable=False)
    estimated_cost_usd: Mapped[float | None] = mapped_column(Numeric(12, 6), nullable=True)
    latency_ms: Mapped[int | None] = mapped_column(nullable=True)
    error_code: Mapped[str | None] = mapped_column(String(80), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now, nullable=False)



class EditorialPerformanceSnapshot(Base):
    """Immutable point-in-time copy of the management performance report."""

    __tablename__ = "editorial_performance_snapshots"
    __table_args__ = (
        CheckConstraint("window_days IN (7, 30, 90)", name="ck_editorial_snapshot_window"),
        CheckConstraint("length(metrics_digest) = 64", name="ck_editorial_snapshot_digest"),
        Index("ix_editorial_performance_snapshots_created", "created_at"),
        Index("ix_editorial_performance_snapshots_window", "window_days", "generated_at"),
    )

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=lambda: str(uuid4()))
    window_days: Mapped[int] = mapped_column(nullable=False)
    window_start: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    generated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    created_by_user_id: Mapped[str | None] = mapped_column(
        ForeignKey("users.id", ondelete="SET NULL"), nullable=True
    )
    metrics_json: Mapped[dict] = mapped_column(JSON, nullable=False)
    metrics_digest: Mapped[str] = mapped_column(String(64), nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now, nullable=False)


class AIAgentDefinition(Base):
    __tablename__ = "ai_agent_definitions"
    __table_args__ = (
        UniqueConstraint("slug", name="uq_ai_agent_definition_slug"),
        CheckConstraint("prompt_version > 0", name="ck_ai_agent_prompt_version"),
        CheckConstraint("daily_request_limit IS NULL OR daily_request_limit > 0", name="ck_ai_agent_daily_request_limit"),
        CheckConstraint("daily_token_limit IS NULL OR daily_token_limit > 0", name="ck_ai_agent_daily_token_limit"),
        CheckConstraint("monthly_budget_usd IS NULL OR monthly_budget_usd >= 0", name="ck_ai_agent_monthly_budget"),
    )

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=lambda: str(uuid4()))
    slug: Mapped[str] = mapped_column(String(80), nullable=False)
    display_name: Mapped[str] = mapped_column(String(160), nullable=False)
    description: Mapped[str] = mapped_column(String(500), nullable=False)
    system_prompt_ciphertext: Mapped[str] = mapped_column(Text, nullable=False)
    supported_tasks: Mapped[list[str]] = mapped_column(JSON, default=list, nullable=False)
    allowed_roles: Mapped[list[str]] = mapped_column(JSON, default=list, nullable=False)
    allowed_tools: Mapped[list[str]] = mapped_column(JSON, default=list, nullable=False)
    assigned_model_id: Mapped[str | None] = mapped_column(ForeignKey("ai_models.id", ondelete="SET NULL"), nullable=True)
    daily_request_limit: Mapped[int | None] = mapped_column(nullable=True)
    daily_token_limit: Mapped[int | None] = mapped_column(nullable=True)
    monthly_budget_usd: Mapped[Decimal | None] = mapped_column(Numeric(12, 6), nullable=True)
    enabled: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    prompt_version: Mapped[int] = mapped_column(default=1, nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now, nullable=False)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now, onupdate=utc_now, nullable=False)


class AIAgentTask(Base):
    __tablename__ = "ai_agent_tasks"
    __table_args__ = (
        CheckConstraint(
            "status IN ('queued', 'running', 'completed', 'failed', 'cancelled')",
            name="ck_ai_agent_task_status",
        ),
        CheckConstraint("autonomy_level BETWEEN 0 AND 5", name="ck_ai_agent_task_autonomy"),
        CheckConstraint("attempts >= 0", name="ck_ai_agent_task_attempts"),
        Index("ix_ai_agent_tasks_owner_status", "requested_by_user_id", "status"),
        Index("ix_ai_agent_tasks_created", "created_at"),
        Index("ix_ai_agent_tasks_retry_of_task_id", "retry_of_task_id"),
        Index("ix_ai_agent_tasks_selected_model_id", "selected_model_id"),
    )

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=lambda: str(uuid4()))
    correlation_id: Mapped[str] = mapped_column(String(36), unique=True, nullable=False, default=lambda: str(uuid4()))
    retry_of_task_id: Mapped[str | None] = mapped_column(
        ForeignKey("ai_agent_tasks.id", ondelete="SET NULL"), nullable=True
    )
    agent_id: Mapped[str] = mapped_column(ForeignKey("ai_agent_definitions.id", ondelete="RESTRICT"), nullable=False)
    requested_by_user_id: Mapped[str] = mapped_column(ForeignKey("users.id", ondelete="RESTRICT"), nullable=False)
    selected_model_id: Mapped[str | None] = mapped_column(ForeignKey("ai_models.id", ondelete="SET NULL"), nullable=True)
    task_type: Mapped[str] = mapped_column(String(80), nullable=False)
    status: Mapped[str] = mapped_column(String(24), default="queued", nullable=False)
    input_ciphertext: Mapped[str] = mapped_column(Text, nullable=False)
    input_digest: Mapped[str] = mapped_column(String(64), nullable=False)
    output_ciphertext: Mapped[str | None] = mapped_column(Text, nullable=True)
    output_digest: Mapped[str | None] = mapped_column(String(64), nullable=True)
    requires_human_review: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    autonomy_level: Mapped[int] = mapped_column(default=1, nullable=False)
    attempts: Mapped[int] = mapped_column(default=0, nullable=False)
    lease_expires_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    error_code: Mapped[str | None] = mapped_column(String(80), nullable=True)
    stop_requested_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    stop_reason: Mapped[str | None] = mapped_column(String(500), nullable=True)
    stop_source: Mapped[str | None] = mapped_column(String(32), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now, nullable=False)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now, onupdate=utc_now, nullable=False)
    completed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)

    runs: Mapped[list["AIAgentRun"]] = relationship(
        back_populates="task", cascade="all, delete-orphan", order_by="AIAgentRun.attempt_number"
    )


class AIAgentWorkflowDefinition(Base):
    __tablename__ = "ai_agent_workflow_definitions"
    __table_args__ = (
        UniqueConstraint("slug", name="uq_ai_agent_workflow_definition_slug"),
        Index("ix_ai_agent_workflow_definitions_enabled_updated", "enabled", "updated_at"),
    )

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=lambda: str(uuid4()))
    slug: Mapped[str] = mapped_column(String(80), nullable=False)
    display_name: Mapped[str] = mapped_column(String(180), nullable=False)
    description: Mapped[str] = mapped_column(String(1000), nullable=False)
    nodes: Mapped[list[dict]] = mapped_column(JSON, default=list, nullable=False)
    enabled: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    created_by_user_id: Mapped[str | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"), nullable=True)
    updated_by_user_id: Mapped[str | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now, nullable=False)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now, onupdate=utc_now, nullable=False)


class AIAgentWorkflowRun(Base):
    __tablename__ = "ai_agent_workflow_runs"
    __table_args__ = (
        UniqueConstraint("requested_by_user_id", "idempotency_key", name="uq_ai_workflow_run_request_key"),
        CheckConstraint(
            "status IN ('queued', 'running', 'awaiting_approval', 'needs_revision', 'completed', 'failed', 'cancelled')",
            name="ck_ai_workflow_run_status",
        ),
        Index("ix_ai_workflow_runs_status_created", "status", "created_at"),
        Index("ix_ai_workflow_runs_owner_created", "requested_by_user_id", "created_at"),
    )

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=lambda: str(uuid4()))
    workflow_id: Mapped[str] = mapped_column(ForeignKey("ai_agent_workflow_definitions.id", ondelete="RESTRICT"), nullable=False)
    workflow_slug: Mapped[str] = mapped_column(String(80), nullable=False)
    workflow_name: Mapped[str] = mapped_column(String(180), nullable=False)
    nodes_snapshot: Mapped[list[dict]] = mapped_column(JSON, nullable=False)
    requested_by_user_id: Mapped[str] = mapped_column(ForeignKey("users.id", ondelete="RESTRICT"), nullable=False)
    idempotency_key: Mapped[str] = mapped_column(String(128), nullable=False)
    input_ciphertext: Mapped[str] = mapped_column(Text, nullable=False)
    input_digest: Mapped[str] = mapped_column(String(64), nullable=False)
    status: Mapped[str] = mapped_column(String(24), default="queued", nullable=False)
    error_code: Mapped[str | None] = mapped_column(String(80), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now, nullable=False)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now, onupdate=utc_now, nullable=False)
    started_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    completed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)


class AIAgentWorkflowNodeRun(Base):
    __tablename__ = "ai_agent_workflow_node_runs"
    __table_args__ = (
        UniqueConstraint("workflow_run_id", "node_key", name="uq_ai_workflow_node_run_key"),
        UniqueConstraint("task_id", name="uq_ai_workflow_node_run_task"),
        CheckConstraint(
            "status IN ('pending', 'queued', 'awaiting_approval', 'completed', 'revision_requested', 'failed', 'skipped')",
            name="ck_ai_workflow_node_run_status",
        ),
        Index("ix_ai_workflow_node_runs_status_updated", "status", "updated_at"),
    )

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=lambda: str(uuid4()))
    workflow_run_id: Mapped[str] = mapped_column(ForeignKey("ai_agent_workflow_runs.id", ondelete="CASCADE"), nullable=False)
    node_key: Mapped[str] = mapped_column(String(40), nullable=False)
    agent_slug: Mapped[str] = mapped_column(String(80), nullable=False)
    task_type: Mapped[str] = mapped_column(String(40), nullable=False)
    depends_on: Mapped[list[str]] = mapped_column(JSON, default=list, nullable=False)
    requires_approval: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    status: Mapped[str] = mapped_column(String(24), default="pending", nullable=False)
    task_id: Mapped[str | None] = mapped_column(ForeignKey("ai_agent_tasks.id", ondelete="SET NULL"), nullable=True)
    error_code: Mapped[str | None] = mapped_column(String(80), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now, nullable=False)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now, onupdate=utc_now, nullable=False)
    completed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)


class AIAgentTaskReview(Base):
    __tablename__ = "ai_agent_task_reviews"
    __table_args__ = (
        CheckConstraint(
            "decision IN ('approved', 'revision_requested', 'rejected')",
            name="ck_ai_agent_task_review_decision",
        ),
        Index("ix_ai_agent_task_reviews_reviewer_created", "reviewer_user_id", "created_at"),
    )

    task_id: Mapped[str] = mapped_column(
        ForeignKey("ai_agent_tasks.id", ondelete="CASCADE"), primary_key=True
    )
    reviewer_user_id: Mapped[str] = mapped_column(
        ForeignKey("users.id", ondelete="RESTRICT"), nullable=False
    )
    decision: Mapped[str] = mapped_column(String(24), nullable=False)
    review_note: Mapped[str] = mapped_column(Text, nullable=False)
    output_digest: Mapped[str] = mapped_column(String(64), nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utc_now, nullable=False
    )


class AIAgentRun(Base):
    __tablename__ = "ai_agent_runs"
    __table_args__ = (
        UniqueConstraint("task_id", "attempt_number", name="uq_ai_agent_run_attempt"),
        CheckConstraint(
            "status IN ('running', 'succeeded', 'failed')",
            name="ck_ai_agent_run_status",
        ),
        CheckConstraint("attempt_number > 0", name="ck_ai_agent_run_attempt"),
        CheckConstraint("input_tokens >= 0 AND output_tokens >= 0", name="ck_ai_agent_run_tokens"),
        Index("ix_ai_agent_runs_created", "created_at"),
    )

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=lambda: str(uuid4()))
    task_id: Mapped[str] = mapped_column(ForeignKey("ai_agent_tasks.id", ondelete="CASCADE"), nullable=False)
    attempt_number: Mapped[int] = mapped_column(nullable=False)
    provider_id: Mapped[str | None] = mapped_column(ForeignKey("ai_providers.id", ondelete="SET NULL"), nullable=True)
    model_id: Mapped[str | None] = mapped_column(ForeignKey("ai_models.id", ondelete="SET NULL"), nullable=True)
    status: Mapped[str] = mapped_column(String(24), nullable=False)
    input_tokens: Mapped[int] = mapped_column(default=0, nullable=False)
    output_tokens: Mapped[int] = mapped_column(default=0, nullable=False)
    latency_ms: Mapped[int | None] = mapped_column(nullable=True)
    error_code: Mapped[str | None] = mapped_column(String(80), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now, nullable=False)
    completed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)

    task: Mapped["AIAgentTask"] = relationship(back_populates="runs")



class NewsComment(Base):
    __tablename__ = "news_comments"
    __table_args__ = (
        CheckConstraint(
            "status IN ('pending', 'approved', 'rejected', 'hidden', 'reported', 'spam')",
            name="ck_news_comments_status",
        ),
        CheckConstraint("report_count >= 0", name="ck_news_comments_report_count"),
        Index("ix_news_comments_article_status_created", "article_id", "status", "created_at"),
        Index("ix_news_comments_author_created", "author_user_id", "created_at"),
        Index("ix_news_comments_parent_status", "parent_id", "status"),
    )

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=lambda: str(uuid4()))
    article_id: Mapped[str] = mapped_column(
        ForeignKey("news_articles.id", ondelete="CASCADE"), nullable=False
    )
    author_user_id: Mapped[str | None] = mapped_column(
        ForeignKey("users.id", ondelete="SET NULL"), nullable=True
    )
    parent_id: Mapped[str | None] = mapped_column(
        ForeignKey("news_comments.id", ondelete="SET NULL"), nullable=True
    )
    content: Mapped[str] = mapped_column(Text, nullable=False)
    status: Mapped[str] = mapped_column(String(16), default="pending", nullable=False)
    report_count: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    moderation_reason: Mapped[str | None] = mapped_column(Text, nullable=True)
    moderated_by_user_id: Mapped[str | None] = mapped_column(
        ForeignKey("users.id", ondelete="SET NULL"), nullable=True
    )
    moderated_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    edited_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now, nullable=False)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utc_now, onupdate=utc_now, nullable=False
    )


class NewsCommentReport(Base):
    __tablename__ = "news_comment_reports"
    __table_args__ = (
        UniqueConstraint("comment_id", "reporter_user_id", name="uq_news_comment_reporter"),
        CheckConstraint(
            "reason IN ('spam', 'abuse', 'threat', 'privacy', 'misinformation', 'other')",
            name="ck_news_comment_reports_reason",
        ),
        CheckConstraint(
            "status IN ('open', 'dismissed', 'actioned')",
            name="ck_news_comment_reports_status",
        ),
        Index("ix_news_comment_reports_status_created", "status", "created_at"),
    )

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=lambda: str(uuid4()))
    comment_id: Mapped[str] = mapped_column(
        ForeignKey("news_comments.id", ondelete="CASCADE"), nullable=False
    )
    reporter_user_id: Mapped[str] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"), nullable=False
    )
    reason: Mapped[str] = mapped_column(String(24), nullable=False)
    details: Mapped[str | None] = mapped_column(String(1000), nullable=True)
    status: Mapped[str] = mapped_column(String(12), default="open", nullable=False)
    reviewed_by_user_id: Mapped[str | None] = mapped_column(
        ForeignKey("users.id", ondelete="SET NULL"), nullable=True
    )
    reviewed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now, nullable=False)


class NewsCommentAppeal(Base):
    __tablename__ = "news_comment_appeals"
    __table_args__ = (
        UniqueConstraint("comment_id", "appellant_user_id", name="uq_news_comment_appeal_user"),
        CheckConstraint(
            "status IN ('pending', 'accepted', 'rejected')",
            name="ck_news_comment_appeals_status",
        ),
        Index("ix_news_comment_appeals_status_created", "status", "created_at"),
    )

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=lambda: str(uuid4()))
    comment_id: Mapped[str] = mapped_column(
        ForeignKey("news_comments.id", ondelete="CASCADE"), nullable=False
    )
    appellant_user_id: Mapped[str] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"), nullable=False
    )
    reason: Mapped[str] = mapped_column(String(1200), nullable=False)
    status: Mapped[str] = mapped_column(String(12), default="pending", nullable=False)
    reviewer_user_id: Mapped[str | None] = mapped_column(
        ForeignKey("users.id", ondelete="SET NULL"), nullable=True
    )
    reviewer_note: Mapped[str | None] = mapped_column(String(1200), nullable=True)
    reviewed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now, nullable=False)


class NewsCommentEvent(Base):
    __tablename__ = "news_comment_events"
    __table_args__ = (
        Index("ix_news_comment_events_comment_created", "comment_id", "created_at"),
    )

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=lambda: str(uuid4()))
    comment_id: Mapped[str] = mapped_column(
        ForeignKey("news_comments.id", ondelete="CASCADE"), nullable=False
    )
    actor_user_id: Mapped[str | None] = mapped_column(
        ForeignKey("users.id", ondelete="SET NULL"), nullable=True
    )
    event_type: Mapped[str] = mapped_column(String(32), nullable=False)
    from_status: Mapped[str | None] = mapped_column(String(16), nullable=True)
    to_status: Mapped[str | None] = mapped_column(String(16), nullable=True)
    reason: Mapped[str | None] = mapped_column(String(1200), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now, nullable=False)


class NewsCommentUserBlock(Base):
    __tablename__ = "news_comment_user_blocks"
    __table_args__ = (
        CheckConstraint(
            "lifted_at IS NULL OR lift_reason IS NOT NULL",
            name="ck_news_comment_user_blocks_lift_reason",
        ),
        Index(
            "ix_news_comment_user_blocks_user_created",
            "user_id",
            "created_at",
        ),
        Index(
            "ix_news_comment_user_blocks_active_expiry",
            "user_id",
            "lifted_at",
            "expires_at",
        ),
    )

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=lambda: str(uuid4()))
    user_id: Mapped[str] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), nullable=False)
    blocked_by_user_id: Mapped[str | None] = mapped_column(
        ForeignKey("users.id", ondelete="SET NULL"), nullable=True
    )
    reason: Mapped[str] = mapped_column(String(1200), nullable=False)
    expires_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    lifted_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    lifted_by_user_id: Mapped[str | None] = mapped_column(
        ForeignKey("users.id", ondelete="SET NULL"), nullable=True
    )
    lift_reason: Mapped[str | None] = mapped_column(String(1200), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now, nullable=False)


class NewsLifecycleEvent(Base):
    __tablename__ = "news_lifecycle_events"
    __table_args__ = (
        CheckConstraint(
            "event_type IN ('published', 'scheduled', 'scheduled_publish', 'schedule_cancelled', 'schedule_blocked', 'unpublished', 'correction_started', 'correction_published', 'retracted')",
            name="ck_news_lifecycle_event_type",
        ),
        Index("ix_news_lifecycle_article_created", "article_id", "created_at"),
        Index("ix_news_lifecycle_article_version", "article_id", "version_number"),
    )

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=lambda: str(uuid4()))
    article_id: Mapped[str] = mapped_column(ForeignKey("news_articles.id", ondelete="CASCADE"), index=True, nullable=False)
    version_number: Mapped[int | None] = mapped_column(nullable=True)
    event_type: Mapped[str] = mapped_column(String(32), nullable=False)
    actor_user_id: Mapped[str | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"), nullable=True)
    actor_type: Mapped[str] = mapped_column(String(20), default="user", nullable=False)
    note: Mapped[str | None] = mapped_column(Text, nullable=True)
    scheduled_for: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    details_json: Mapped[dict] = mapped_column(JSON, default=dict, nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now, nullable=False)



class NewsAssignment(Base):
    __tablename__ = "news_assignments"
    __table_args__ = (
        CheckConstraint(
            "assignment_type IN ('reporting', 'editing', 'copy_edit', 'fact_check', 'legal_review', 'publication')",
            name="ck_news_assignment_type",
        ),
        CheckConstraint(
            "status IN ('assigned', 'accepted', 'in_progress', 'blocked', 'completed', 'cancelled')",
            name="ck_news_assignment_status",
        ),
        CheckConstraint(
            "priority IN ('low', 'normal', 'high', 'urgent')",
            name="ck_news_assignment_priority",
        ),
        Index("ix_news_assignments_assignee_status_due", "assigned_to_user_id", "status", "due_at"),
        Index("ix_news_assignments_article_status", "article_id", "status"),
    )

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=lambda: str(uuid4()))
    article_id: Mapped[str] = mapped_column(ForeignKey("news_articles.id", ondelete="CASCADE"), index=True, nullable=False)
    assigned_to_user_id: Mapped[str] = mapped_column(ForeignKey("users.id", ondelete="RESTRICT"), index=True, nullable=False)
    assigned_by_user_id: Mapped[str] = mapped_column(ForeignKey("users.id", ondelete="RESTRICT"), index=True, nullable=False)
    assignment_type: Mapped[str] = mapped_column(String(32), nullable=False)
    status: Mapped[str] = mapped_column(String(24), default="assigned", nullable=False)
    priority: Mapped[str] = mapped_column(String(16), default="normal", nullable=False)
    due_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    note: Mapped[str | None] = mapped_column(Text, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now, nullable=False)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now, onupdate=utc_now, nullable=False)
    completed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)


class NewsAssignmentEvent(Base):
    __tablename__ = "news_assignment_events"
    __table_args__ = (
        Index("ix_news_assignment_events_assignment_created", "assignment_id", "created_at"),
    )

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=lambda: str(uuid4()))
    assignment_id: Mapped[str] = mapped_column(ForeignKey("news_assignments.id", ondelete="CASCADE"), index=True, nullable=False)
    actor_user_id: Mapped[str | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"), nullable=True)
    event_type: Mapped[str] = mapped_column(String(32), nullable=False)
    from_status: Mapped[str | None] = mapped_column(String(24), nullable=True)
    to_status: Mapped[str | None] = mapped_column(String(24), nullable=True)
    note: Mapped[str | None] = mapped_column(Text, nullable=True)
    details_json: Mapped[dict] = mapped_column(JSON, default=dict, nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now, nullable=False)



class UserNotification(Base):
    __tablename__ = "user_notifications"
    __table_args__ = (
        CheckConstraint(
            "notification_type IN ('assignment_created', 'assignment_status_changed', 'assignment_cancelled', 'feedback_assigned', 'staff_message_received', 'staff_message_mention', 'breaking_news_created', 'breaking_news_updated', 'comment_moderation_update')",
            name="ck_user_notification_type",
        ),
        Index("ix_user_notifications_recipient_read_created", "recipient_user_id", "read_at", "created_at"),
        Index("ix_user_notifications_resource", "resource_type", "resource_id"),
    )

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=lambda: str(uuid4()))
    recipient_user_id: Mapped[str] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True, nullable=False)
    actor_user_id: Mapped[str | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"), nullable=True)
    notification_type: Mapped[str] = mapped_column(String(48), nullable=False)
    title: Mapped[str] = mapped_column(String(200), nullable=False)
    message: Mapped[str] = mapped_column(Text, nullable=False)
    resource_type: Mapped[str] = mapped_column(String(32), nullable=False)
    resource_id: Mapped[str] = mapped_column(String(36), nullable=False)
    action_url: Mapped[str] = mapped_column(String(500), nullable=False)
    read_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now, nullable=False)


class UserSavedArticle(Base):
    __tablename__ = "user_saved_articles"
    __table_args__ = (
        UniqueConstraint("user_id", "article_id", name="uq_user_saved_article"),
        Index("ix_user_saved_articles_user_saved", "user_id", "saved_at"),
        Index("ix_user_saved_articles_article", "article_id"),
    )

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=lambda: str(uuid4()))
    user_id: Mapped[str] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), nullable=False)
    article_id: Mapped[str] = mapped_column(ForeignKey("news_articles.id", ondelete="CASCADE"), nullable=False)
    saved_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now, nullable=False)



class NewsletterSubscription(Base):
    __tablename__ = "newsletter_subscriptions"
    __table_args__ = (
        UniqueConstraint("email_digest", name="uq_newsletter_subscription_email_digest"),
        CheckConstraint(
            "status IN ('pending', 'active', 'unsubscribed')",
            name="ck_newsletter_subscription_status",
        ),
        Index("ix_newsletter_subscriptions_status_created", "status", "created_at"),
    )

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=lambda: str(uuid4()))
    email_digest: Mapped[str] = mapped_column(String(64), nullable=False)
    email_ciphertext: Mapped[str] = mapped_column(Text, nullable=False)
    status: Mapped[str] = mapped_column(String(16), default="pending", nullable=False)
    verification_token_digest: Mapped[str | None] = mapped_column(String(64), nullable=True)
    verification_expires_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    unsubscribe_token_digest: Mapped[str | None] = mapped_column(String(64), nullable=True)
    unsubscribe_token_ciphertext: Mapped[str | None] = mapped_column(Text, nullable=True)
    consent_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    confirmed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    unsubscribed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now, nullable=False)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now, onupdate=utc_now, nullable=False)


class BreakingNewsEvent(Base):
    """Append-only editorial history for breaking-news control changes."""

    __tablename__ = "breaking_news_events"
    __table_args__ = (
        CheckConstraint(
            "event_type IN ('created', 'updated', 'deactivated')",
            name="ck_breaking_news_event_type",
        ),
        Index("ix_breaking_news_events_item_created", "breaking_news_item_id", "created_at"),
        Index("ix_breaking_news_events_article_created", "article_id", "created_at"),
    )

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=lambda: str(uuid4()))
    breaking_news_item_id: Mapped[str | None] = mapped_column(
        ForeignKey("breaking_news_items.id", ondelete="SET NULL"), nullable=True
    )
    article_id: Mapped[str | None] = mapped_column(
        ForeignKey("news_articles.id", ondelete="SET NULL"), nullable=True
    )
    actor_user_id: Mapped[str | None] = mapped_column(
        ForeignKey("users.id", ondelete="SET NULL"), nullable=True
    )
    event_type: Mapped[str] = mapped_column(String(24), nullable=False)
    before_state: Mapped[dict | None] = mapped_column(JSON, nullable=True)
    after_state: Mapped[dict | None] = mapped_column(JSON, nullable=True)
    reason: Mapped[str | None] = mapped_column(String(500), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now, nullable=False)


class BreakingNewsItem(Base):
    __tablename__ = "breaking_news_items"
    __table_args__ = (
        CheckConstraint(
            "priority IN ('normal', 'important', 'urgent', 'critical')",
            name="ck_breaking_news_priority",
        ),
        CheckConstraint(
            "ends_at IS NULL OR starts_at IS NULL OR ends_at > starts_at",
            name="ck_breaking_news_time_window",
        ),
        Index("ix_breaking_news_active_window", "is_active", "starts_at", "ends_at"),
        Index("ix_breaking_news_article", "article_id"),
    )

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=lambda: str(uuid4()))
    article_id: Mapped[str] = mapped_column(
        ForeignKey("news_articles.id", ondelete="CASCADE"), nullable=False
    )
    priority: Mapped[str] = mapped_column(String(16), default="urgent", nullable=False)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    starts_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now, nullable=False)
    ends_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    internal_note: Mapped[str | None] = mapped_column(String(500), nullable=True)
    created_by_user_id: Mapped[str | None] = mapped_column(
        ForeignKey("users.id", ondelete="SET NULL"), nullable=True
    )
    updated_by_user_id: Mapped[str | None] = mapped_column(
        ForeignKey("users.id", ondelete="SET NULL"), nullable=True
    )
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now, nullable=False)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now, onupdate=utc_now, nullable=False)



class ReaderFeedback(Base):
    __tablename__ = "reader_feedback"
    __table_args__ = (
        UniqueConstraint("tracking_digest", name="uq_reader_feedback_tracking_digest"),
        CheckConstraint(
            "feedback_type IN ('correction', 'complaint')",
            name="ck_reader_feedback_type",
        ),
        CheckConstraint(
            "status IN ('received', 'triaged', 'in_review', 'resolved', 'rejected')",
            name="ck_reader_feedback_status",
        ),
        Index("ix_reader_feedback_status_created", "status", "created_at"),
        Index("ix_reader_feedback_assignee_status", "assigned_to_user_id", "status"),
        Index("ix_reader_feedback_article", "article_id"),
    )

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=lambda: str(uuid4()))
    tracking_digest: Mapped[str] = mapped_column(String(64), nullable=False)
    feedback_type: Mapped[str] = mapped_column(String(16), nullable=False)
    article_id: Mapped[str | None] = mapped_column(
        ForeignKey("news_articles.id", ondelete="SET NULL"), nullable=True
    )
    title_ciphertext: Mapped[str] = mapped_column(Text, nullable=False)
    message_ciphertext: Mapped[str] = mapped_column(Text, nullable=False)
    contact_email_ciphertext: Mapped[str | None] = mapped_column(Text, nullable=True)
    status: Mapped[str] = mapped_column(String(24), default="received", nullable=False)
    assigned_to_user_id: Mapped[str | None] = mapped_column(
        ForeignKey("users.id", ondelete="SET NULL"), nullable=True
    )
    public_resolution: Mapped[str | None] = mapped_column(Text, nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utc_now, nullable=False
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utc_now, onupdate=utc_now, nullable=False
    )
    resolved_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)


class ReaderFeedbackEvent(Base):
    __tablename__ = "reader_feedback_events"
    __table_args__ = (
        CheckConstraint(
            "event_type IN ('received', 'status_changed', 'assigned', 'updated')",
            name="ck_reader_feedback_event_type",
        ),
        Index("ix_reader_feedback_events_feedback_created", "feedback_id", "created_at"),
    )

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=lambda: str(uuid4()))
    feedback_id: Mapped[str] = mapped_column(
        ForeignKey("reader_feedback.id", ondelete="CASCADE"), nullable=False
    )
    actor_user_id: Mapped[str | None] = mapped_column(
        ForeignKey("users.id", ondelete="SET NULL"), nullable=True
    )
    event_type: Mapped[str] = mapped_column(String(24), nullable=False)
    from_status: Mapped[str | None] = mapped_column(String(24), nullable=True)
    to_status: Mapped[str | None] = mapped_column(String(24), nullable=True)
    public_message: Mapped[str | None] = mapped_column(Text, nullable=True)
    internal_note_ciphertext: Mapped[str | None] = mapped_column(Text, nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utc_now, nullable=False
    )


class MediaAsset(Base):
    __tablename__ = "media_assets"
    __table_args__ = (
        CheckConstraint("media_type IN ('image','video','audio','document','illustration','infographic','other')", name="ck_media_asset_type"),
        CheckConstraint("license_code IN ('public_domain','cc0','cc_by_4_0','cc_by_sa_4_0','cc_by_nc_4_0','cc_by_nd_4_0','cc_by_nc_sa_4_0','editorial_permission','direct_permission','all_rights_reserved','custom','unknown')", name="ck_media_asset_license"),
        CheckConstraint("rights_status IN ('pending','cleared','restricted','disputed','rejected')", name="ck_media_asset_rights_status"),
        Index("ix_media_assets_rights_active_updated", "rights_status", "is_active", "updated_at"),
    )

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=lambda: str(uuid4()))
    title: Mapped[str] = mapped_column(String(200), nullable=False)
    media_type: Mapped[str] = mapped_column(String(24), nullable=False)
    storage_url: Mapped[str] = mapped_column(String(2048), nullable=False)
    upload_source: Mapped[str] = mapped_column(String(16), default="external", nullable=False)
    storage_key: Mapped[str | None] = mapped_column(String(255), nullable=True, unique=True)
    original_filename: Mapped[str | None] = mapped_column(String(255), nullable=True)
    detected_mime_type: Mapped[str | None] = mapped_column(String(100), nullable=True)
    sha256_digest: Mapped[str | None] = mapped_column(String(64), nullable=True)
    file_size_bytes: Mapped[int | None] = mapped_column(BigInteger, nullable=True)
    scan_status: Mapped[str] = mapped_column(String(20), default="not_applicable", nullable=False)
    scan_engine: Mapped[str | None] = mapped_column(String(80), nullable=True)
    scanned_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    origin_url: Mapped[str | None] = mapped_column(String(2048), nullable=True)
    creator_name: Mapped[str] = mapped_column(String(180), nullable=False)
    rights_holder: Mapped[str] = mapped_column(String(180), nullable=False)
    license_code: Mapped[str] = mapped_column(String(40), default="unknown", nullable=False)
    license_url: Mapped[str | None] = mapped_column(String(2048), nullable=True)
    permitted_uses: Mapped[list[str]] = mapped_column(JSON, default=list, nullable=False)
    publication_restrictions: Mapped[str | None] = mapped_column(Text, nullable=True)
    required_attribution: Mapped[str | None] = mapped_column(String(1000), nullable=True)
    evidence_url: Mapped[str | None] = mapped_column(String(2048), nullable=True)
    rights_status: Mapped[str] = mapped_column(String(24), default="pending", nullable=False)
    rights_expires_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    rights_verified_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    rights_review_note: Mapped[str | None] = mapped_column(Text, nullable=True)
    reviewed_by_user_id: Mapped[str | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"), nullable=True)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    created_by_user_id: Mapped[str | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"), nullable=True)
    updated_by_user_id: Mapped[str | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now, nullable=False)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now, onupdate=utc_now, nullable=False)


class NewsMediaAttachment(Base):
    __tablename__ = "news_media_attachments"
    __table_args__ = (
        ForeignKeyConstraint(["article_id", "version_number"], ["news_versions.article_id", "news_versions.version_number"], ondelete="CASCADE"),
        UniqueConstraint("asset_id", "article_id", "version_number", name="uq_news_media_attachment_asset_version"),
        CheckConstraint("usage_context IN ('web','print','social','newsletter','broadcast','archive','internal')", name="ck_news_media_attachment_usage"),
        CheckConstraint("display_order >= 0 AND display_order <= 10000", name="ck_news_media_attachment_order"),
        Index("ix_news_media_attachments_article_version", "article_id", "version_number", "display_order"),
    )

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=lambda: str(uuid4()))
    asset_id: Mapped[str] = mapped_column(ForeignKey("media_assets.id", ondelete="CASCADE"), nullable=False)
    article_id: Mapped[str] = mapped_column(String(36), nullable=False)
    version_number: Mapped[int] = mapped_column(nullable=False)
    usage_context: Mapped[str] = mapped_column(String(24), default="web", nullable=False)
    alt_text: Mapped[str | None] = mapped_column(String(500), nullable=True)
    caption: Mapped[str | None] = mapped_column(Text, nullable=True)
    display_order: Mapped[int] = mapped_column(default=0, nullable=False)
    attached_by_user_id: Mapped[str | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now, nullable=False)


class MediaRightsEvent(Base):
    __tablename__ = "media_rights_events"
    __table_args__ = (
        CheckConstraint("event_type IN ('created','metadata_updated','rights_reviewed','attached','detached','deactivated')", name="ck_media_rights_event_type"),
        Index("ix_media_rights_events_asset_created", "asset_id", "created_at"),
    )

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=lambda: str(uuid4()))
    asset_id: Mapped[str] = mapped_column(ForeignKey("media_assets.id", ondelete="CASCADE"), nullable=False)
    actor_user_id: Mapped[str | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"), nullable=True)
    event_type: Mapped[str] = mapped_column(String(24), nullable=False)
    from_status: Mapped[str | None] = mapped_column(String(24), nullable=True)
    to_status: Mapped[str | None] = mapped_column(String(24), nullable=True)
    note: Mapped[str | None] = mapped_column(Text, nullable=True)
    changed_fields: Mapped[list[str]] = mapped_column(JSON, default=list, nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now, nullable=False)



class NotificationPreference(Base):
    __tablename__ = "notification_preferences"

    user_id: Mapped[str] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), primary_key=True)
    assignment_notifications: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    feedback_notifications: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    message_notifications: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    breaking_news_notifications: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    comment_notifications: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    daily_digest_notifications: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now, onupdate=utc_now, nullable=False)



class NotificationDigestDelivery(Base):
    __tablename__ = "notification_digest_deliveries"
    __table_args__ = (
        UniqueConstraint("user_id", "period_key", name="uq_notification_digest_user_period"),
        CheckConstraint(
            "status IN ('pending', 'sending', 'sent', 'failed', 'delivery_unknown', 'cancelled')",
            name="ck_notification_digest_delivery_status",
        ),
        CheckConstraint("notification_count >= 0", name="ck_notification_digest_count"),
        CheckConstraint(
            "manual_resolution IS NULL OR manual_resolution IN ('confirmed_sent', 'confirmed_not_sent')",
            name="ck_notification_digest_manual_resolution",
        ),
        CheckConstraint(
            "(manual_resolution IS NULL AND reviewed_at IS NULL AND review_note IS NULL) OR "
            "(manual_resolution IS NOT NULL AND reviewed_at IS NOT NULL AND review_note IS NOT NULL)",
            name="ck_notification_digest_review_complete",
        ),
        Index("ix_notification_digest_delivery_due", "status", "next_attempt_at", "lease_until"),
    )

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=lambda: str(uuid4()))
    user_id: Mapped[str] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), nullable=False)
    period_key: Mapped[str] = mapped_column(String(10), nullable=False)
    notification_count: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    status: Mapped[str] = mapped_column(String(16), default="pending", nullable=False)
    attempt_count: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    next_attempt_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    lease_until: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    sent_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    last_error_code: Mapped[str | None] = mapped_column(String(80), nullable=True)
    manual_resolution: Mapped[str | None] = mapped_column(String(24), nullable=True)
    reviewed_by_user_id: Mapped[str | None] = mapped_column(
        ForeignKey("users.id", ondelete="SET NULL"), nullable=True
    )
    reviewed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    review_note: Mapped[str | None] = mapped_column(String(1200), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now, nullable=False)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now, onupdate=utc_now, nullable=False)




class StaffMessageThread(Base):
    __tablename__ = "staff_message_threads"
    __table_args__ = (
        CheckConstraint("thread_type IN ('direct', 'story')", name="ck_staff_message_thread_type"),
        CheckConstraint("(thread_type = 'direct' AND article_id IS NULL) OR (thread_type = 'story' AND article_id IS NOT NULL)", name="ck_staff_message_thread_article"),
        Index("ix_staff_message_threads_updated", "updated_at"),
    )

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=lambda: str(uuid4()))
    thread_type: Mapped[str] = mapped_column(String(16), nullable=False)
    title: Mapped[str] = mapped_column(String(180), nullable=False)
    article_id: Mapped[str | None] = mapped_column(ForeignKey("news_articles.id", ondelete="SET NULL"), nullable=True)
    created_by_user_id: Mapped[str] = mapped_column(ForeignKey("users.id", ondelete="RESTRICT"), nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now, nullable=False)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now, onupdate=utc_now, nullable=False)


class StaffMessageThreadMember(Base):
    __tablename__ = "staff_message_thread_members"
    __table_args__ = (
        UniqueConstraint("thread_id", "user_id", name="uq_staff_message_thread_member"),
        Index("ix_staff_message_thread_members_user", "user_id", "thread_id"),
    )

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=lambda: str(uuid4()))
    thread_id: Mapped[str] = mapped_column(ForeignKey("staff_message_threads.id", ondelete="CASCADE"), nullable=False)
    user_id: Mapped[str] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), nullable=False)
    last_read_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    muted: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    joined_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now, nullable=False)


class StaffMessage(Base):
    __tablename__ = "staff_messages"
    __table_args__ = (
        CheckConstraint("length(body) > 0 AND length(body) <= 5000", name="ck_staff_message_body_length"),
        Index("ix_staff_messages_thread_created", "thread_id", "created_at", "id"),
    )

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=lambda: str(uuid4()))
    thread_id: Mapped[str] = mapped_column(ForeignKey("staff_message_threads.id", ondelete="CASCADE"), nullable=False)
    sender_user_id: Mapped[str] = mapped_column(ForeignKey("users.id", ondelete="RESTRICT"), nullable=False)
    body: Mapped[str] = mapped_column(Text, nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now, nullable=False)


class StaffMessageMention(Base):
    __tablename__ = "staff_message_mentions"
    __table_args__ = (
        UniqueConstraint("message_id", "mentioned_user_id", name="uq_staff_message_mention_recipient"),
        Index("ix_staff_message_mentions_recipient_created", "mentioned_user_id", "created_at"),
    )

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=lambda: str(uuid4()))
    message_id: Mapped[str] = mapped_column(
        ForeignKey("staff_messages.id", ondelete="CASCADE"), nullable=False
    )
    thread_id: Mapped[str] = mapped_column(
        ForeignKey("staff_message_threads.id", ondelete="CASCADE"), nullable=False
    )
    mentioned_user_id: Mapped[str] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"), nullable=False
    )
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now, nullable=False)




class NewsletterCampaign(Base):
    __tablename__ = "newsletter_campaigns"
    __table_args__ = (
        CheckConstraint("campaign_type IN ('daily_digest', 'selected_stories', 'custom')", name="ck_newsletter_campaign_type"),
        CheckConstraint("cadence IN ('once', 'daily')", name="ck_newsletter_campaign_cadence"),
        CheckConstraint("status IN ('draft', 'scheduled', 'sending', 'sent', 'failed', 'needs_review', 'cancelled')", name="ck_newsletter_campaign_status"),
        Index("ix_newsletter_campaigns_due", "status", "next_run_at"),
    )

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=lambda: str(uuid4()))
    name: Mapped[str] = mapped_column(String(180), nullable=False)
    subject: Mapped[str] = mapped_column(String(240), nullable=False)
    introduction: Mapped[str] = mapped_column(Text, nullable=False)
    campaign_type: Mapped[str] = mapped_column(String(24), nullable=False)
    cadence: Mapped[str] = mapped_column(String(12), default="once", nullable=False)
    article_slugs: Mapped[list[str]] = mapped_column(JSON, default=list, nullable=False)
    status: Mapped[str] = mapped_column(String(16), default="draft", nullable=False)
    scheduled_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    next_run_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    last_enqueued_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    last_sent_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    created_by_user_id: Mapped[str] = mapped_column(ForeignKey("users.id", ondelete="RESTRICT"), nullable=False)
    updated_by_user_id: Mapped[str] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now, nullable=False)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now, onupdate=utc_now, nullable=False)


class NewsletterCampaignDelivery(Base):
    __tablename__ = "newsletter_campaign_deliveries"
    __table_args__ = (
        UniqueConstraint("campaign_id", "subscription_id", "period_key", name="uq_newsletter_campaign_delivery_period"),
        CheckConstraint("status IN ('pending', 'sending', 'sent', 'failed', 'delivery_unknown')", name="ck_newsletter_campaign_delivery_status"),
        Index("ix_newsletter_campaign_deliveries_due", "status", "next_attempt_at", "lease_until"),
    )

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=lambda: str(uuid4()))
    campaign_id: Mapped[str] = mapped_column(ForeignKey("newsletter_campaigns.id", ondelete="CASCADE"), nullable=False)
    subscription_id: Mapped[str] = mapped_column(ForeignKey("newsletter_subscriptions.id", ondelete="CASCADE"), nullable=False)
    period_key: Mapped[str] = mapped_column(String(32), nullable=False)
    status: Mapped[str] = mapped_column(String(16), default="pending", nullable=False)
    attempt_count: Mapped[int] = mapped_column(default=0, nullable=False)
    next_attempt_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    lease_until: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    sent_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    last_error_code: Mapped[str | None] = mapped_column(String(80), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now, nullable=False)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now, onupdate=utc_now, nullable=False)
