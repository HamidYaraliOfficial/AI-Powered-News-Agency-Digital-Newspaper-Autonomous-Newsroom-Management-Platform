from datetime import date, timedelta, datetime, timezone
from difflib import get_close_matches
import re
from typing import Literal

from fastapi import APIRouter, Depends, HTTPException, Query, Request, status
from sqlalchemy import Integer, and_, asc, case, cast, desc, extract, func, or_, select
from sqlalchemy.orm import Session, selectinload

from app.database import get_db
from app.rbac_service import active_role_slugs
from app.audit_service import add_audit_event
from app.dependencies import get_current_user, require_permissions, require_roles
from app.media_rights import ensure_version_media_rights, public_media_for_version
from app.models import NewsApproval, NewsArticle, NewsCategory, NewsSource, NewsSourceReview, NewsVersion, NewsTag, ReporterProfile, NewsFactCheck, NewsLegalReview, NewsLifecycleEvent, User, utc_now
from app.schemas import (
    EditorialDecisionRequest,
    NewsDraftCreate,
    NewsDraftResponse,
    NewsDraftUpdate,
    NewsEditorialDetailResponse,
    NewsSourceResponse,
    NewsApprovalResponse,
    NewsCategoryCreate,
    NewsCategoryUpdate,
    NewsCategoryResponse,
    NewsCategoryAdminResponse,
    NewsCategoryStaffCandidate,
    NewsPublicResponse,
    NewsPublicTimelineEventResponse,
    NewsPublicTimelineResponse,
    NewsSourceCreate,
    NewsSourceReviewRequest,
    NewsSourceLifecycleUpdate,
    NewsSourceReviewResponse,
    NewsVersionResponse,
    NewsRiskUpdate,
    FactCheckDecisionRequest,
    LegalReviewRequest,
    NewsFactCheckResponse,
    NewsLegalReviewResponse,
    NewsLifecycleEventResponse,
    NewsScheduleRequest,
    NewsUnpublishRequest,
    NewsCorrectionCreate,
    NewsRetractionRequest,
    NewsSearchResponse,
    NewsSearchItemResponse,
    NewsAdminSearchResponse,
    NewsAdminSearchItemResponse,
    NewsArchiveBucketResponse,
    NewsSearchItemResponse,
    NewsSearchSuggestionResponse,
    NewsSitemapItemResponse,
    NewsTagInput,
    NewsTagResponse,
    ReporterPublicSummary,
    NewsPublicNoticeResponse,
)


router = APIRouter(prefix="/api/news", tags=["news"])

PUBLIC_REPORTER_ROLES = {
    "reporter", "correspondent", "investigative_journalist", "political_reporter",
    "economic_reporter", "technology_reporter", "sports_reporter", "international_reporter",
    "social_reporter", "science_reporter", "culture_reporter", "photojournalist", "video_journalist",
}

AUTHOR_ROLES = ("reporter", "section_editor", "editor_in_chief", "super_admin")
EDITOR_ROLES = ("section_editor", "editor_in_chief", "super_admin")
PUBLISH_ROLES = ("editor_in_chief", "super_admin")
FACT_CHECK_ROLES = ("fact_checker", "editor_in_chief", "super_admin")
LEGAL_REVIEW_ROLES = ("legal_reviewer", "editor_in_chief", "super_admin")
RISK_LEVELS = {"routine", "sensitive", "high"}
PUBLIC_ARTICLE_STATES = (
    "published",
    "correction_draft",
    "correction_submitted",
    "correction_approved",
    "correction_revision_required",
    "correction_rejected",
)


def _draft_response(article: NewsArticle) -> NewsDraftResponse:
    current_version = next(
        (version for version in article.versions if version.version_number == article.current_version_number),
        None,
    )
    return NewsDraftResponse(
        id=article.id,
        slug=article.slug,
        title=article.title,
        subtitle=article.subtitle,
        summary=article.summary,
        body=article.body,
        content_type=current_version.content_type if current_version else "news",
        tags=[
            NewsTagResponse(id=tag.id, name=tag.name, slug=tag.slug)
            for tag in (current_version.tags if current_version else [])
        ],
        status=article.status,
        risk_level=article.risk_level,
        risk_assessment_note=article.risk_assessment_note,
        scheduled_publish_at=article.scheduled_publish_at,
        scheduled_by_user_id=article.scheduled_by_user_id,
        retracted_at=article.retracted_at,
        retraction_note=article.retraction_note,
        current_version_number=article.current_version_number,
        published_version_number=article.published_version_number,
        author_user_id=article.author_user_id,
        created_at=article.created_at,
        updated_at=article.updated_at,
    )


JOURNALIST_PUBLIC_ROLES = {
    "reporter", "correspondent", "investigative_journalist", "political_reporter",
    "economic_reporter", "technology_reporter", "sports_reporter", "international_reporter",
    "social_reporter", "science_reporter", "culture_reporter", "photojournalist", "video_journalist",
}


def _public_reporter_summary(db: Session, user_id: str) -> ReporterPublicSummary | None:
    profile = db.scalar(
        select(ReporterProfile)
        .join(User, User.id == ReporterProfile.user_id)
        .where(
            ReporterProfile.user_id == user_id,
            ReporterProfile.is_public.is_(True),
            User.is_active.is_(True),
        )
    )
    if profile is None:
        return None
    staff_user = db.get(User, user_id)
    if staff_user is None or not active_role_slugs(db, staff_user).intersection(JOURNALIST_PUBLIC_ROLES):
        return None
    return ReporterPublicSummary(
        slug=profile.slug,
        display_name=profile.display_name,
        job_title=profile.job_title,
        expertise=profile.expertise or [],
        image_url=profile.image_url,
    )


def _public_response(article: NewsArticle, version: NewsVersion, db: Session | None = None) -> NewsPublicResponse:
    if article.published_at is None:
        raise HTTPException(status_code=404, detail="Published article not found")
    correction_event = None
    if db is not None:
        correction_event = db.scalar(
            select(NewsLifecycleEvent)
            .where(
                NewsLifecycleEvent.article_id == article.id,
                NewsLifecycleEvent.version_number == version.version_number,
                NewsLifecycleEvent.event_type == "correction_published",
            )
            .order_by(desc(NewsLifecycleEvent.created_at))
            .limit(1)
        )
    return NewsPublicResponse(
        id=article.id,
        slug=article.slug,
        title=version.title,
        subtitle=version.subtitle,
        summary=version.summary,
        body=version.body,
        content_type=version.content_type,
        tags=[NewsTagResponse(id=tag.id, name=tag.name, slug=tag.slug) for tag in version.tags],
        category_id=article.category_id,
        published_at=article.published_at,
        reporter=_public_reporter_summary(db, article.author_user_id) if db is not None else None,
        media_assets=public_media_for_version(db, article.id, version.version_number) if db is not None else [],
        version_number=version.version_number,
        public_notice_type="correction" if correction_event else None,
        public_notice=(
            "این خبر پس از انتشار اولیه اصلاح شده است. نسخهٔ فعلی، نسخهٔ تأییدشدهٔ اصلاح‌شده است."
            if correction_event else None
        ),
        public_notice_at=correction_event.created_at if correction_event else None,
    )


def _sync_version_tags(
    db: Session,
    version: NewsVersion,
    tag_inputs: list[NewsTagInput],
) -> None:
    by_slug: dict[str, NewsTagInput] = {}
    for item in tag_inputs:
        existing_input = by_slug.get(item.slug)
        if existing_input and existing_input.name != item.name:
            raise HTTPException(status_code=422, detail="A tag slug cannot map to multiple names in one request")
        by_slug[item.slug] = item
    if len(by_slug) > 20:
        raise HTTPException(status_code=422, detail="A news version cannot have more than 20 tags")

    tags: list[NewsTag] = []
    for item in by_slug.values():
        tag = db.scalar(select(NewsTag).where(NewsTag.slug == item.slug))
        if tag is None:
            tag = NewsTag(name=item.name, slug=item.slug)
            db.add(tag)
            db.flush()
        elif tag.name != item.name:
            raise HTTPException(status_code=409, detail="Tag slug already exists with a different name")
        tags.append(tag)
    version.tags = tags


def _get_article(db: Session, article_id: str, *, for_update: bool = False) -> NewsArticle:
    statement = select(NewsArticle).where(NewsArticle.id == article_id)
    if for_update:
        statement = statement.with_for_update()
    article = db.scalar(statement)
    if article is None:
        raise HTTPException(status_code=404, detail="News article not found")
    return article


def _ensure_owner_or_admin(article: NewsArticle, user: User) -> None:
    if article.author_user_id != user.id and user.role != "super_admin":
        raise HTTPException(status_code=403, detail="You cannot modify this news article")


def _ensure_category(db: Session, category_id: str | None) -> None:
    if category_id is None:
        return
    category = db.get(NewsCategory, category_id)
    if category is None or not category.is_active:
        raise HTTPException(status_code=422, detail="The selected category is unavailable")





def _latest_fact_check(db: Session, article: NewsArticle) -> NewsFactCheck | None:
    return db.scalar(
        select(NewsFactCheck)
        .where(
            NewsFactCheck.article_id == article.id,
            NewsFactCheck.version_number == article.current_version_number,
        )
        .order_by(desc(NewsFactCheck.created_at), desc(NewsFactCheck.id))
        .limit(1)
    )


def _latest_legal_review(db: Session, article: NewsArticle) -> NewsLegalReview | None:
    return db.scalar(
        select(NewsLegalReview)
        .where(
            NewsLegalReview.article_id == article.id,
            NewsLegalReview.version_number == article.current_version_number,
        )
        .order_by(desc(NewsLegalReview.created_at), desc(NewsLegalReview.id))
        .limit(1)
    )





def _record_lifecycle_event(
    db: Session,
    *,
    article: NewsArticle,
    event_type: str,
    actor_user_id: str | None,
    note: str | None = None,
    scheduled_for: datetime | None = None,
    actor_type: str = "user",
    details: dict | None = None,
) -> NewsLifecycleEvent:
    event = NewsLifecycleEvent(
        article_id=article.id,
        version_number=article.current_version_number,
        event_type=event_type,
        actor_user_id=actor_user_id,
        actor_type=actor_type,
        note=note,
        scheduled_for=scheduled_for,
        details_json=details or {},
    )
    db.add(event)
    return event


def _ensure_publication_gates(
    db: Session,
    article: NewsArticle,
    *,
    publisher_user_id: str,
) -> NewsApproval:
    approval = db.scalar(
        select(NewsApproval)
        .where(
            NewsApproval.article_id == article.id,
            NewsApproval.version_number == article.current_version_number,
            NewsApproval.decision == "approved",
            NewsApproval.approver_user_id != article.author_user_id,
        )
        .order_by(desc(NewsApproval.created_at))
        .limit(1)
    )
    if approval is None:
        raise HTTPException(status_code=409, detail="The current version has no matching approval")
    fact_check = _require_verified_fact_check(db, article)
    legal_review = None
    if article.risk_level in {"sensitive", "high"}:
        legal_review = _require_legal_clearance(db, article, fact_check)
    approver = db.get(User, approval.approver_user_id)
    if approver is None or not approver.is_active or approver.role not in EDITOR_ROLES:
        raise HTTPException(status_code=409, detail="Editorial approver is no longer an active authorized editor")
    publisher = db.get(User, publisher_user_id)
    if publisher is None or not publisher.is_active or publisher.role not in PUBLISH_ROLES:
        raise HTTPException(status_code=403, detail="Publisher is no longer an active authorized publisher")
    reviewers = {article.author_user_id, approval.approver_user_id, fact_check.reviewer_user_id}
    if legal_review is not None:
        reviewers.add(legal_review.reviewer_user_id)
    if publisher_user_id in reviewers:
        raise HTTPException(
            status_code=403,
            detail="Publisher must be independent from the author and all required reviewers",
        )
    ensure_version_media_rights(db, article)
    return approval


def _require_verified_fact_check(db: Session, article: NewsArticle) -> NewsFactCheck:
    fact_check = _latest_fact_check(db, article)
    if fact_check is None or fact_check.decision != "verified":
        raise HTTPException(
            status_code=409,
            detail="The current version requires an independent verified fact-check before editorial approval or publication",
        )
    if fact_check.reviewer_user_id == article.author_user_id:
        raise HTTPException(status_code=409, detail="Fact-check reviewer must be independent from the article author")
    reviewer = db.get(User, fact_check.reviewer_user_id)
    if reviewer is None or not reviewer.is_active or reviewer.role not in FACT_CHECK_ROLES:
        raise HTTPException(status_code=409, detail="Fact-check reviewer is no longer an active authorized reviewer")
    return fact_check


def _require_legal_clearance(
    db: Session,
    article: NewsArticle,
    fact_check: NewsFactCheck,
) -> NewsLegalReview:
    legal_review = _latest_legal_review(db, article)
    if legal_review is None or legal_review.decision != "cleared":
        raise HTTPException(
            status_code=409,
            detail="Sensitive and high-risk stories require an independent legal clearance for the current version",
        )
    if legal_review.reviewer_user_id in {article.author_user_id, fact_check.reviewer_user_id}:
        raise HTTPException(
            status_code=409,
            detail="Legal review must be independent from both the author and fact-check reviewer",
        )
    reviewer = db.get(User, legal_review.reviewer_user_id)
    if reviewer is None or not reviewer.is_active or reviewer.role not in LEGAL_REVIEW_ROLES:
        raise HTTPException(status_code=409, detail="Legal reviewer is no longer an active authorized reviewer")
    return legal_review


@router.get("", response_model=list[NewsPublicResponse])
def list_published_news(
    offset: int = Query(default=0, ge=0),
    limit: int = Query(default=20, ge=1, le=100),
    category_id: str | None = None,
    db: Session = Depends(get_db),
) -> list[NewsPublicResponse]:
    statement = (
        select(NewsArticle, NewsVersion)
        .join(
            NewsVersion,
            and_(
                NewsVersion.article_id == NewsArticle.id,
                NewsVersion.version_number == NewsArticle.published_version_number,
            ),
        )
        .where(
            NewsArticle.status.in_(PUBLIC_ARTICLE_STATES),
            NewsArticle.published_version_number.is_not(None),
        )
        .order_by(desc(NewsArticle.published_at))
        .offset(offset)
        .limit(limit)
    )
    if category_id:
        statement = statement.where(NewsArticle.category_id == category_id)
    rows = db.execute(statement).all()
    return [_public_response(article, version, db) for article, version in rows]




def _category_public_response(category: NewsCategory) -> NewsCategoryResponse:
    return NewsCategoryResponse(
        id=category.id,
        name=category.name,
        slug=category.slug,
        description=category.description,
        parent_id=category.parent_id,
        image_url=category.image_url,
        seo_title=category.seo_title,
        seo_description=category.seo_description,
        display_order=category.display_order,
    )


def _category_admin_response(category: NewsCategory) -> NewsCategoryAdminResponse:
    return NewsCategoryAdminResponse(
        **_category_public_response(category).model_dump(),
        responsible_user_id=category.responsible_user_id,
        is_active=category.is_active,
        created_at=category.created_at,
        updated_at=category.updated_at,
    )


def _validate_category_parent(
    db: Session,
    parent_id: str | None,
    *,
    category_id: str | None = None,
) -> None:
    if parent_id is None:
        return
    parent = db.get(NewsCategory, parent_id)
    if parent is None or not parent.is_active:
        raise HTTPException(status_code=404, detail="Parent category not found or inactive")
    visited: set[str] = set()
    cursor: NewsCategory | None = parent
    while cursor is not None:
        if category_id is not None and cursor.id == category_id:
            raise HTTPException(status_code=409, detail="Category hierarchy cannot contain a cycle")
        if cursor.id in visited:
            raise HTTPException(status_code=409, detail="Existing category hierarchy is inconsistent")
        visited.add(cursor.id)
        cursor = db.get(NewsCategory, cursor.parent_id) if cursor.parent_id else None


def _validate_category_owner(db: Session, responsible_user_id: str | None) -> None:
    if responsible_user_id is None:
        return
    owner = db.get(User, responsible_user_id)
    if owner is None or not owner.is_active:
        raise HTTPException(status_code=404, detail="Category owner not found or inactive")
    eligible_roles = {"section_editor", "editor_in_chief", "super_admin"}
    if not active_role_slugs(db, owner).intersection(eligible_roles):
        raise HTTPException(
            status_code=422,
            detail="Category owner must be an active section editor or newsroom administrator",
        )


@router.get("/categories", response_model=list[NewsCategoryResponse])
def list_categories(db: Session = Depends(get_db)) -> list[NewsCategoryResponse]:
    categories = db.scalars(
        select(NewsCategory)
        .where(NewsCategory.is_active.is_(True))
        .order_by(NewsCategory.display_order, NewsCategory.name)
    ).all()
    return [_category_public_response(category) for category in categories]




@router.get("/categories/staff", response_model=list[NewsCategoryStaffCandidate])
def search_category_staff(
    query: str = Query(min_length=2, max_length=160),
    db: Session = Depends(get_db),
    user: User = Depends(require_roles("editor_in_chief", "super_admin")),
) -> list[NewsCategoryStaffCandidate]:
    candidates = db.scalars(
        select(User)
        .where(
            User.is_active.is_(True),
            func.lower(User.email).contains(query.lower()),
        )
        .order_by(User.email)
        .limit(30)
    ).all()
    eligible_roles = {"section_editor", "editor_in_chief", "super_admin"}
    results = []
    for candidate in candidates:
        roles = sorted(active_role_slugs(db, candidate))
        if eligible_roles.intersection(roles):
            results.append(
                NewsCategoryStaffCandidate(
                    id=candidate.id,
                    email=candidate.email,
                    roles=roles,
                )
            )
    return results

@router.get("/categories/manage", response_model=list[NewsCategoryAdminResponse])
def manage_categories(
    db: Session = Depends(get_db),
    user: User = Depends(require_roles("editor_in_chief", "super_admin")),
) -> list[NewsCategoryAdminResponse]:
    categories = db.scalars(
        select(NewsCategory).order_by(NewsCategory.display_order, NewsCategory.name)
    ).all()
    return [_category_admin_response(category) for category in categories]





def _public_search_conditions():
    return [
        NewsArticle.status.in_(PUBLIC_ARTICLE_STATES),
        NewsArticle.published_version_number.is_not(None),
        NewsArticle.published_at.is_not(None),
    ]


def _search_term_suggestions(db: Session, query_text: str) -> list[str]:
    tokens = re.findall(r"[\w-]{4,}", query_text.casefold())
    if not tokens:
        return []
    recent_titles = db.scalars(
        select(NewsVersion.title)
        .join(
            NewsArticle,
            and_(
                NewsArticle.id == NewsVersion.article_id,
                NewsArticle.published_version_number == NewsVersion.version_number,
            ),
        )
        .where(
            NewsArticle.status.in_(PUBLIC_ARTICLE_STATES),
            NewsArticle.published_at.is_not(None),
        )
        .order_by(desc(NewsArticle.published_at))
        .limit(400)
    ).all()
    vocabulary: set[str] = set()
    for title in recent_titles:
        vocabulary.update(token.casefold() for token in re.findall(r"[\w-]{4,}", title))
    suggestions: list[str] = []
    corrected_tokens = list(tokens)
    changed = False
    for index, token in enumerate(tokens):
        if token in vocabulary:
            continue
        matches = get_close_matches(token, sorted(vocabulary), n=1, cutoff=0.78)
        if matches:
            corrected_tokens[index] = matches[0]
            changed = True
    if changed:
        suggestions.append(" ".join(corrected_tokens))
    return suggestions


def _search_item(article: NewsArticle, version: NewsVersion) -> NewsSearchItemResponse:
    return NewsSearchItemResponse(
        id=article.id,
        slug=article.slug,
        title=version.title,
        subtitle=version.subtitle,
        summary=version.summary,
        category_id=article.category_id,
        content_type=version.content_type,
        tags=[NewsTagResponse(id=tag.id, name=tag.name, slug=tag.slug) for tag in version.tags],
        published_at=article.published_at,
        version_number=version.version_number,
    )


@router.get(
    "/{slug}/related",
    response_model=list[NewsSearchItemResponse],
)
def list_related_published_news(
    slug: str,
    limit: int = Query(default=6, ge=1, le=12),
    db: Session = Depends(get_db),
) -> list[NewsSearchItemResponse]:
    """Return bounded, published-only editorially related stories.

    Ranking is deterministic: shared tags first, then shared category and
    content type. Only each article's current published version is eligible.
    """
    source_article = db.scalar(
        select(NewsArticle).where(
            NewsArticle.slug == slug,
            *_public_search_conditions(),
        )
    )
    if source_article is None:
        raise HTTPException(status_code=404, detail="Published article not found")

    source_version = db.scalar(
        select(NewsVersion)
        .where(
            NewsVersion.article_id == source_article.id,
            NewsVersion.version_number == source_article.published_version_number,
        )
        .options(selectinload(NewsVersion.tags))
    )
    if source_version is None:
        raise HTTPException(status_code=404, detail="Published article version not found")

    source_tag_ids = {tag.id for tag in source_version.tags}
    signals = []
    if source_tag_ids:
        signals.append(NewsVersion.tags.any(NewsTag.id.in_(source_tag_ids)))
    if source_article.category_id is not None:
        signals.append(NewsArticle.category_id == source_article.category_id)
    signals.append(NewsVersion.content_type == source_version.content_type)
    if not signals:
        return []

    candidates = db.execute(
        select(NewsArticle, NewsVersion)
        .join(
            NewsVersion,
            and_(
                NewsVersion.article_id == NewsArticle.id,
                NewsVersion.version_number == NewsArticle.published_version_number,
            ),
        )
        .where(
            *_public_search_conditions(),
            NewsArticle.id != source_article.id,
            or_(*signals),
        )
        .options(selectinload(NewsVersion.tags))
        .order_by(desc(NewsArticle.published_at), desc(NewsArticle.id))
        .limit(60)
    ).all()

    ranked: list[tuple[int, datetime, str, NewsArticle, NewsVersion]] = []
    for article, version in candidates:
        candidate_tag_ids = {tag.id for tag in version.tags}
        shared_tag_count = len(source_tag_ids.intersection(candidate_tag_ids))
        same_category = (
            source_article.category_id is not None
            and article.category_id == source_article.category_id
        )
        same_content_type = version.content_type == source_version.content_type
        score = (shared_tag_count * 10) + (4 if same_category else 0) + (1 if same_content_type else 0)
        ranked.append(
            (
                score,
                article.published_at,
                article.id,
                article,
                version,
            )
        )

    ranked.sort(key=lambda item: (item[0], item[1], item[2]), reverse=True)
    return [
        _search_item(article, version)
        for _, _, _, article, version in ranked[:limit]
    ]


@router.get("/tags", response_model=list[NewsTagResponse])
def list_public_news_tags(db: Session = Depends(get_db)) -> list[NewsTagResponse]:
    tags = db.scalars(
        select(NewsTag)
        .join(NewsTag.versions)
        .join(NewsVersion.article)
        .where(
            NewsArticle.status.in_(PUBLIC_ARTICLE_STATES),
            NewsArticle.published_version_number == NewsVersion.version_number,
            NewsArticle.published_at.is_not(None),
        )
        .distinct()
        .order_by(NewsTag.name)
    ).all()
    return [NewsTagResponse(id=tag.id, name=tag.name, slug=tag.slug) for tag in tags]


@router.get("/search/suggestions", response_model=list[NewsSearchSuggestionResponse])
def search_published_news_suggestions(
    q: str = Query(min_length=2, max_length=120),
    db: Session = Depends(get_db),
) -> list[NewsSearchSuggestionResponse]:
    pattern = f"%{q.strip()}%"
    rows = db.execute(
        select(NewsArticle, NewsVersion)
        .join(
            NewsVersion,
            and_(
                NewsVersion.article_id == NewsArticle.id,
                NewsVersion.version_number == NewsArticle.published_version_number,
            ),
        )
        .where(*_public_search_conditions(), NewsVersion.title.ilike(pattern))
        .order_by(desc(NewsArticle.published_at), desc(NewsArticle.id))
        .limit(6)
    ).all()
    return [
        NewsSearchSuggestionResponse(
            title=version.title,
            slug=article.slug,
            category_id=article.category_id,
            published_at=article.published_at,
        )
        for article, version in rows
    ]


@router.get("/search", response_model=NewsSearchResponse)
def search_published_news(
    q: str | None = Query(default=None, min_length=1, max_length=120),
    category: str | None = Query(default=None, min_length=1, max_length=160),
    author_id: str | None = Query(default=None, min_length=1, max_length=36),
    author_slug: str | None = Query(default=None, min_length=2, max_length=160),
    tag: str | None = Query(default=None, min_length=1, max_length=80),
    content_type: str | None = Query(default=None, min_length=1, max_length=32),
    from_date: date | None = None,
    to_date: date | None = None,
    year: int | None = Query(default=None, ge=1900, le=2200),
    month: int | None = Query(default=None, ge=1, le=12),
    sort_by: Literal["date", "title", "relevance"] = "date",
    sort_order: Literal["asc", "desc"] = "desc",
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=20, ge=1, le=50),
    db: Session = Depends(get_db),
) -> NewsSearchResponse:
    if author_id and author_slug:
        raise HTTPException(status_code=422, detail="Use either author_slug or author_id, not both")
    if month is not None and year is None:
        raise HTTPException(status_code=422, detail="A year is required when filtering by month")
    if from_date and to_date and to_date < from_date:
        raise HTTPException(status_code=422, detail="End date must be on or after start date")
    valid_content_types = {
        "news", "report", "analysis", "opinion", "interview", "feature",
        "investigative", "photo_gallery", "video", "podcast", "announcement", "newsletter",
    }
    if content_type is not None and content_type not in valid_content_types:
        raise HTTPException(status_code=422, detail="Unsupported content type")

    conditions = _public_search_conditions()
    query_text = q.strip() if q else ""

    if query_text:
        pattern = f"%{query_text}%"
        conditions.append(
            or_(
                NewsVersion.title.ilike(pattern),
                NewsVersion.subtitle.ilike(pattern),
                NewsVersion.summary.ilike(pattern),
                NewsVersion.body.ilike(pattern),
            )
        )

    if category is not None:
        category_record = db.scalar(
            select(NewsCategory).where(
                NewsCategory.slug == category,
                NewsCategory.is_active.is_(True),
            )
        )
        if category_record is None:
            raise HTTPException(status_code=404, detail="News category not found")
        conditions.append(NewsArticle.category_id == category_record.id)

    if author_slug is not None:
        profile = db.scalar(
            select(ReporterProfile)
            .join(User, User.id == ReporterProfile.user_id)
            .where(
                ReporterProfile.slug == author_slug,
                ReporterProfile.is_public.is_(True),
                User.is_active.is_(True),
            )
        )
        profile_user = db.get(User, profile.user_id) if profile is not None else None
        if (
            profile is None
            or profile_user is None
            or not active_role_slugs(db, profile_user).intersection(PUBLIC_REPORTER_ROLES)
        ):
            raise HTTPException(status_code=404, detail="Public reporter profile not found")
        conditions.append(NewsArticle.author_user_id == profile.user_id)
    elif author_id is not None:
        conditions.append(NewsArticle.author_user_id == author_id)

    if content_type is not None:
        conditions.append(NewsVersion.content_type == content_type)

    if tag is not None:
        tag_record = db.scalar(select(NewsTag).where(NewsTag.slug == tag))
        if tag_record is None:
            raise HTTPException(status_code=404, detail="News tag not found")
        conditions.append(NewsVersion.tags.any(NewsTag.id == tag_record.id))

    if year is not None:
        if month is None:
            start = datetime(year, 1, 1, tzinfo=timezone.utc)
            end = datetime(year + 1, 1, 1, tzinfo=timezone.utc)
        else:
            start = datetime(year, month, 1, tzinfo=timezone.utc)
            end = datetime(year + 1, 1, 1, tzinfo=timezone.utc) if month == 12 else datetime(year, month + 1, 1, tzinfo=timezone.utc)
        conditions.extend((NewsArticle.published_at >= start, NewsArticle.published_at < end))

    if from_date is not None:
        conditions.append(NewsArticle.published_at >= datetime.combine(from_date, datetime.min.time(), tzinfo=timezone.utc))
    if to_date is not None:
        end_exclusive = to_date + timedelta(days=1)
        conditions.append(NewsArticle.published_at < datetime.combine(end_exclusive, datetime.min.time(), tzinfo=timezone.utc))

    statement = (
        select(NewsArticle, NewsVersion)
        .join(
            NewsVersion,
            and_(
                NewsVersion.article_id == NewsArticle.id,
                NewsVersion.version_number == NewsArticle.published_version_number,
            ),
        )
        .where(*conditions)
    )
    total = int(
        db.scalar(
            select(func.count(NewsArticle.id))
            .select_from(NewsArticle)
            .join(
                NewsVersion,
                and_(
                    NewsVersion.article_id == NewsArticle.id,
                    NewsVersion.version_number == NewsArticle.published_version_number,
                ),
            )
            .where(*conditions)
        ) or 0
    )

    if sort_by == "title":
        order_expression = asc(NewsVersion.title) if sort_order == "asc" else desc(NewsVersion.title)
        statement = statement.order_by(order_expression, desc(NewsArticle.published_at), desc(NewsArticle.id))
    elif sort_by == "relevance" and query_text:
        exact_rank = case(
            (func.lower(NewsVersion.title) == query_text.casefold(), 0),
            (NewsVersion.title.ilike(query_text + "%"), 1),
            (NewsVersion.summary.ilike("%" + query_text + "%"), 2),
            else_=3,
        )
        statement = statement.order_by(asc(exact_rank), desc(NewsArticle.published_at), desc(NewsArticle.id))
    else:
        order_expression = asc(NewsArticle.published_at) if sort_order == "asc" else desc(NewsArticle.published_at)
        statement = statement.order_by(order_expression, desc(NewsArticle.id))

    rows = db.execute(
        statement.offset((page - 1) * page_size).limit(page_size)
    ).all()
    suggestions = _search_term_suggestions(db, query_text) if total == 0 and query_text else []
    return NewsSearchResponse(
        items=[_search_item(article, version) for article, version in rows],
        total=total,
        page=page,
        page_size=page_size,
        page_count=(total + page_size - 1) // page_size,
        suggestions=suggestions,
    )


@router.get("/search/manage", response_model=NewsAdminSearchResponse)
def search_newsroom_records(
    q: str | None = Query(default=None, min_length=1, max_length=120),
    status_filter: str | None = Query(default=None, min_length=1, max_length=32),
    category: str | None = Query(default=None, min_length=1, max_length=160),
    author_id: str | None = Query(default=None, min_length=1, max_length=36),
    content_type: str | None = Query(default=None, min_length=1, max_length=32),
    tag: str | None = Query(default=None, min_length=1, max_length=80),
    from_date: date | None = None,
    to_date: date | None = None,
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=20, ge=1, le=100),
    db: Session = Depends(get_db),
    user: User = Depends(require_roles(*EDITOR_ROLES)),
) -> NewsAdminSearchResponse:
    if from_date and to_date and to_date < from_date:
        raise HTTPException(status_code=422, detail="End date must be on or after start date")
    conditions = []
    if status_filter is not None:
        allowed_statuses = {
            "draft", "submitted", "initial_review", "editing", "fact_checking",
            "legal_review", "section_approval", "chief_editor_review", "final_approval",
            "scheduled", "published", "revision_required", "rejected", "on_hold",
            "needs_evidence", "suspended", "retracted", "archived",
            "correction_draft", "correction_submitted", "correction_approved",
            "correction_revision_required", "correction_rejected",
        }
        if status_filter not in allowed_statuses:
            raise HTTPException(status_code=422, detail="Unsupported newsroom status")
        conditions.append(NewsArticle.status == status_filter)
    if category is not None:
        category_record = db.scalar(select(NewsCategory).where(NewsCategory.slug == category))
        if category_record is None:
            raise HTTPException(status_code=404, detail="News category not found")
        conditions.append(NewsArticle.category_id == category_record.id)
    if author_id is not None:
        conditions.append(NewsArticle.author_user_id == author_id)
    if content_type is not None:
        conditions.append(NewsVersion.content_type == content_type)
    if tag is not None:
        tag_record = db.scalar(select(NewsTag).where(NewsTag.slug == tag))
        if tag_record is None:
            raise HTTPException(status_code=404, detail="News tag not found")
        conditions.append(NewsVersion.tags.any(NewsTag.id == tag_record.id))
    if from_date is not None:
        conditions.append(NewsArticle.updated_at >= datetime.combine(from_date, datetime.min.time(), tzinfo=timezone.utc))
    if to_date is not None:
        conditions.append(NewsArticle.updated_at < datetime.combine(to_date + timedelta(days=1), datetime.min.time(), tzinfo=timezone.utc))
    if q:
        pattern = f"%{q.strip()}%"
        conditions.append(
            or_(
                NewsVersion.title.ilike(pattern),
                NewsVersion.subtitle.ilike(pattern),
                NewsVersion.summary.ilike(pattern),
                NewsVersion.body.ilike(pattern),
            )
        )

    statement = (
        select(NewsArticle, NewsVersion)
        .join(
            NewsVersion,
            and_(
                NewsVersion.article_id == NewsArticle.id,
                NewsVersion.version_number == NewsArticle.current_version_number,
            ),
        )
        .where(*conditions)
    )
    total = int(
        db.scalar(
            select(func.count(NewsArticle.id))
            .select_from(NewsArticle)
            .join(
                NewsVersion,
                and_(
                    NewsVersion.article_id == NewsArticle.id,
                    NewsVersion.version_number == NewsArticle.current_version_number,
                ),
            )
            .where(*conditions)
        ) or 0
    )
    rows = db.execute(
        statement.order_by(desc(NewsArticle.updated_at), desc(NewsArticle.id))
        .offset((page - 1) * page_size).limit(page_size)
    ).all()
    return NewsAdminSearchResponse(
        items=[
            NewsAdminSearchItemResponse(
                id=article.id,
                slug=article.slug,
                title=version.title,
                status=article.status,
                category_id=article.category_id,
                author_user_id=article.author_user_id,
                content_type=version.content_type,
                tags=[NewsTagResponse(id=tag_item.id, name=tag_item.name, slug=tag_item.slug) for tag_item in version.tags],
                current_version_number=article.current_version_number,
                published_version_number=article.published_version_number,
                updated_at=article.updated_at,
            )
            for article, version in rows
        ],
        total=total,
        page=page,
        page_size=page_size,
        page_count=(total + page_size - 1) // page_size,
    )


@router.get("/feed", response_model=list[NewsSearchItemResponse])
def public_news_feed(
    limit: int = Query(default=50, ge=1, le=100),
    db: Session = Depends(get_db),
) -> list[NewsSearchItemResponse]:
    rows = db.execute(
        select(NewsArticle, NewsVersion)
        .join(
            NewsVersion,
            and_(
                NewsVersion.article_id == NewsArticle.id,
                NewsVersion.version_number == NewsArticle.published_version_number,
            ),
        )
        .where(
            NewsArticle.status.in_(PUBLIC_ARTICLE_STATES),
            NewsArticle.published_version_number.is_not(None),
            NewsArticle.published_at.is_not(None),
        )
        .order_by(desc(NewsArticle.published_at), desc(NewsArticle.id))
        .limit(limit)
    ).all()
    return [_search_item(article, version) for article, version in rows]


@router.get("/sitemap", response_model=list[NewsSitemapItemResponse])
def public_news_sitemap_entries(
    offset: int = Query(default=0, ge=0),
    limit: int = Query(default=1000, ge=1, le=1000),
    db: Session = Depends(get_db),
) -> list[NewsSitemapItemResponse]:
    rows = db.execute(
        select(NewsArticle.slug, NewsArticle.published_at)
        .where(
            NewsArticle.status.in_(PUBLIC_ARTICLE_STATES),
            NewsArticle.published_version_number.is_not(None),
            NewsArticle.published_at.is_not(None),
        )
        .order_by(desc(NewsArticle.published_at), NewsArticle.slug)
        .offset(offset)
        .limit(limit)
    ).all()
    return [
        NewsSitemapItemResponse(slug=row.slug, published_at=row.published_at)
        for row in rows
    ]


@router.get("/archive", response_model=list[NewsArchiveBucketResponse])
def list_public_news_archive(
    year: int | None = Query(default=None, ge=1900, le=2200),
    db: Session = Depends(get_db),
) -> list[NewsArchiveBucketResponse]:
    year_expression = cast(extract("year", NewsArticle.published_at), Integer)
    month_expression = cast(extract("month", NewsArticle.published_at), Integer)
    statement = (
        select(
            year_expression.label("year"),
            month_expression.label("month"),
            func.count(NewsArticle.id).label("article_count"),
        )
        .where(
            NewsArticle.status.in_(PUBLIC_ARTICLE_STATES),
            NewsArticle.published_version_number.is_not(None),
            NewsArticle.published_at.is_not(None),
        )
        .group_by(year_expression, month_expression)
        .order_by(desc(year_expression), desc(month_expression))
    )
    if year is not None:
        statement = statement.where(year_expression == year)
    rows = db.execute(statement).all()
    return [
        NewsArchiveBucketResponse(
            year=int(row.year),
            month=int(row.month),
            article_count=int(row.article_count),
        )
        for row in rows
    ]


@router.post("/categories", response_model=NewsCategoryAdminResponse, status_code=status.HTTP_201_CREATED)
def create_category(
    payload: NewsCategoryCreate,
    request: Request,
    db: Session = Depends(get_db),
    user: User = Depends(require_roles("editor_in_chief", "super_admin")),
) -> NewsCategoryAdminResponse:
    if db.scalar(select(NewsCategory.id).where(NewsCategory.slug == payload.slug)):
        raise HTTPException(status_code=409, detail="This category slug is already in use")
    _validate_category_parent(db, payload.parent_id)
    _validate_category_owner(db, payload.responsible_user_id)
    category = NewsCategory(
        name=payload.name,
        slug=payload.slug,
        description=payload.description,
        parent_id=payload.parent_id,
        image_url=str(payload.image_url) if payload.image_url else None,
        responsible_user_id=payload.responsible_user_id,
        seo_title=payload.seo_title,
        seo_description=payload.seo_description,
        display_order=payload.display_order,
        is_active=True,
    )
    db.add(category)
    db.flush()
    add_audit_event(
        db,
        action="news.category.created",
        resource_type="news_category",
        resource_id=category.id,
        actor_user_id=user.id,
        metadata={"slug": category.slug, "parent_id": category.parent_id},
        request_id=getattr(request.state, "request_id", None),
    )
    db.commit()
    db.refresh(category)
    return _category_admin_response(category)


@router.patch("/categories/{category_id}", response_model=NewsCategoryAdminResponse)
def update_category(
    category_id: str,
    payload: NewsCategoryUpdate,
    request: Request,
    db: Session = Depends(get_db),
    user: User = Depends(require_roles("editor_in_chief", "super_admin")),
) -> NewsCategoryAdminResponse:
    category = db.get(NewsCategory, category_id)
    if category is None:
        raise HTTPException(status_code=404, detail="Category not found")
    changes = payload.model_dump(exclude_unset=True)
    if not changes:
        return _category_admin_response(category)
    required_fields = {"name", "slug", "display_order", "is_active"}
    if any(field in changes and changes[field] is None for field in required_fields):
        raise HTTPException(status_code=422, detail="Required category fields cannot be null")
    new_slug = changes.get("slug")
    if new_slug and new_slug != category.slug and db.scalar(
        select(NewsCategory.id).where(NewsCategory.slug == new_slug)
    ):
        raise HTTPException(status_code=409, detail="This category slug is already in use")
    if "parent_id" in changes:
        _validate_category_parent(db, changes["parent_id"], category_id=category.id)
    if "responsible_user_id" in changes:
        _validate_category_owner(db, changes["responsible_user_id"])
    if changes.get("is_active") is False:
        active_child = db.scalar(
            select(NewsCategory.id).where(
                NewsCategory.parent_id == category.id,
                NewsCategory.is_active.is_(True),
            ).limit(1)
        )
        if active_child:
            raise HTTPException(status_code=409, detail="Move or deactivate active child categories first")
    if "image_url" in changes:
        changes["image_url"] = str(changes["image_url"]) if changes["image_url"] else None
    for field, value in changes.items():
        setattr(category, field, value)
    category.updated_at = utc_now()
    add_audit_event(
        db,
        action="news.category.updated",
        resource_type="news_category",
        resource_id=category.id,
        actor_user_id=user.id,
        metadata={"changed_fields": sorted(changes.keys())},
        request_id=getattr(request.state, "request_id", None),
    )
    db.commit()
    db.refresh(category)
    return _category_admin_response(category)


@router.delete("/categories/{category_id}", response_model=NewsCategoryAdminResponse)
def deactivate_category(
    category_id: str,
    request: Request,
    db: Session = Depends(get_db),
    user: User = Depends(require_roles("editor_in_chief", "super_admin")),
) -> NewsCategoryAdminResponse:
    category = db.get(NewsCategory, category_id)
    if category is None:
        raise HTTPException(status_code=404, detail="Category not found")
    active_child = db.scalar(
        select(NewsCategory.id).where(
            NewsCategory.parent_id == category.id,
            NewsCategory.is_active.is_(True),
        ).limit(1)
    )
    if active_child:
        raise HTTPException(status_code=409, detail="Move or deactivate active child categories first")
    if category.is_active:
        category.is_active = False
        category.updated_at = utc_now()
        add_audit_event(
            db,
            action="news.category.deactivated",
            resource_type="news_category",
            resource_id=category.id,
            actor_user_id=user.id,
            request_id=getattr(request.state, "request_id", None),
        )
        db.commit()
        db.refresh(category)
    return _category_admin_response(category)




@router.get("/editorial/queue", response_model=list[NewsDraftResponse])
def list_editorial_queue(
    queue_status: str = Query(default="submitted", alias="status"),
    db: Session = Depends(get_db),
    user: User = Depends(require_roles(*EDITOR_ROLES)),
) -> list[NewsDraftResponse]:
    if queue_status not in {"submitted", "approved"}:
        raise HTTPException(status_code=422, detail="Queue status must be submitted or approved")
    status_values = ("submitted", "correction_submitted") if queue_status == "submitted" else ("approved", "correction_approved")
    articles = db.scalars(
        select(NewsArticle)
        .where(NewsArticle.status.in_(status_values))
        .order_by(desc(NewsArticle.updated_at))
        .limit(100)
    ).all()
    return [_draft_response(article) for article in articles]


@router.get("/drafts/mine", response_model=list[NewsDraftResponse])
def list_my_drafts(
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
) -> list[NewsDraftResponse]:
    articles = db.scalars(
        select(NewsArticle)
        .where(NewsArticle.author_user_id == user.id)
        .order_by(desc(NewsArticle.updated_at))
    ).all()
    return [_draft_response(article) for article in articles]


@router.post("/drafts", response_model=NewsDraftResponse, status_code=status.HTTP_201_CREATED)
def create_news_draft(
    payload: NewsDraftCreate,
    request: Request,
    db: Session = Depends(get_db),
    user: User = Depends(require_roles(*AUTHOR_ROLES)),
) -> NewsDraftResponse:
    _ensure_category(db, payload.category_id)
    if db.scalar(select(NewsArticle.id).where(NewsArticle.slug == payload.slug)):
        raise HTTPException(status_code=409, detail="This news slug is already in use")

    article = NewsArticle(
        slug=payload.slug,
        title=payload.title,
        subtitle=payload.subtitle,
        summary=payload.summary,
        body=payload.body,
        category_id=payload.category_id,
        author_user_id=user.id,
        status="draft",
        current_version_number=1,
    )
    db.add(article)
    db.flush()
    db.add(
        NewsVersion(
            article_id=article.id,
            version_number=1,
            title=payload.title,
            subtitle=payload.subtitle,
            summary=payload.summary,
            body=payload.body,
            content_type=payload.content_type,
            edit_note=payload.edit_note,
            created_by_user_id=user.id,
        )
    )
    db.flush()
    created_version = db.scalar(
        select(NewsVersion).where(
            NewsVersion.article_id == article.id,
            NewsVersion.version_number == 1,
        )
    )
    if created_version is not None:
        _sync_version_tags(db, created_version, payload.tags)
    add_audit_event(
        db,
        action="news.draft_created",
        resource_type="news_article",
        resource_id=article.id,
        actor_user_id=user.id,
        metadata={"version": 1, "slug": article.slug},
        request_id=getattr(request.state, "request_id", None),
    )
    db.commit()
    db.refresh(article)
    return _draft_response(article)


@router.patch("/{article_id}", response_model=NewsDraftResponse)
def update_news_draft(
    article_id: str,
    payload: NewsDraftUpdate,
    request: Request,
    db: Session = Depends(get_db),
    user: User = Depends(require_roles(*AUTHOR_ROLES)),
) -> NewsDraftResponse:
    article = _get_article(db, article_id, for_update=True)
    _ensure_owner_or_admin(article, user)
    if article.status not in {"draft", "revision_required", "rejected", "correction_draft", "correction_revision_required", "correction_rejected"}:
        raise HTTPException(status_code=409, detail="Only editable drafts can be changed")

    changes = payload.model_dump(exclude_unset=True)
    edit_note = changes.pop("edit_note", "Content update")
    requested_content_type = changes.pop("content_type", None)
    tag_inputs = changes.pop("tags", None)
    metadata_changed = requested_content_type is not None or "tags" in payload.model_fields_set
    if not changes and not metadata_changed:
        raise HTTPException(status_code=422, detail="At least one content field must be provided")
    if "tags" in payload.model_fields_set and tag_inputs is None:
        raise HTTPException(status_code=422, detail="Tags must be an array; use an empty array to clear tags")
    if "category_id" in changes:
        _ensure_category(db, changes["category_id"])

    previous_version = db.scalar(
        select(NewsVersion).where(
            NewsVersion.article_id == article.id,
            NewsVersion.version_number == article.current_version_number,
        )
    )
    if previous_version is None:
        raise HTTPException(status_code=409, detail="Current news version is missing")

    for field, value in changes.items():
        setattr(article, field, value)

    next_version = article.current_version_number + 1
    article.current_version_number = next_version
    article.status = "correction_draft" if article.published_version_number is not None else "draft"
    article.updated_at = utc_now()
    next_content_type = requested_content_type or previous_version.content_type
    next_version_record = NewsVersion(
        article_id=article.id,
        version_number=next_version,
        title=article.title,
        subtitle=article.subtitle,
        summary=article.summary,
        body=article.body,
        content_type=next_content_type,
        edit_note=edit_note,
        created_by_user_id=user.id,
    )
    db.add(next_version_record)
    db.flush()
    if tag_inputs is not None:
        _sync_version_tags(db, next_version_record, tag_inputs)
    else:
        next_version_record.tags = list(previous_version.tags)
    add_audit_event(
        db,
        action="news.draft_updated",
        resource_type="news_article",
        resource_id=article.id,
        actor_user_id=user.id,
        metadata={"version": next_version},
        request_id=getattr(request.state, "request_id", None),
    )
    db.commit()
    db.refresh(article)
    return _draft_response(article)


@router.post("/{article_id}/sources", status_code=status.HTTP_201_CREATED)
def add_news_source(
    article_id: str,
    payload: NewsSourceCreate,
    request: Request,
    db: Session = Depends(get_db),
    user: User = Depends(require_roles(*AUTHOR_ROLES)),
) -> dict:
    article = _get_article(db, article_id, for_update=True)
    _ensure_owner_or_admin(article, user)
    if article.status in {"published", "retracted"}:
        raise HTTPException(status_code=409, detail="Sources for published stories require a correction workflow")
    source = NewsSource(
        article_id=article.id,
        version_number=article.current_version_number,
        title=payload.title,
        url=str(payload.url),
        source_type=payload.source_type,
        confidentiality_level=payload.confidentiality_level,
        lifecycle_status="active",
        note=payload.note,
        created_by_user_id=user.id,
    )
    db.add(source)
    db.flush()
    add_audit_event(
        db,
        action="news.source_added",
        resource_type="news_article",
        resource_id=article.id,
        actor_user_id=user.id,
        metadata={"source_type": source.source_type},
        request_id=getattr(request.state, "request_id", None),
    )
    db.commit()
    db.refresh(source)
    return {
        "id": source.id,
        "article_id": source.article_id,
        "version_number": source.version_number,
        "title": source.title,
        "url": source.url,
        "source_type": source.source_type,
        "confidentiality_level": source.confidentiality_level,
        "lifecycle_status": source.lifecycle_status,
        "note": source.note,
        "created_at": source.created_at,
    }


@router.post(
    "/{article_id}/sources/{source_id}/review",
    response_model=NewsSourceReviewResponse,
    status_code=status.HTTP_201_CREATED,
)
def review_news_source(
    article_id: str,
    source_id: str,
    payload: NewsSourceReviewRequest,
    request: Request,
    db: Session = Depends(get_db),
    user: User = Depends(require_permissions("news.source.review")),
) -> NewsSourceReviewResponse:
    article = _get_article(db, article_id, for_update=True)
    source = db.scalar(
        select(NewsSource)
        .where(NewsSource.id == source_id, NewsSource.article_id == article.id)
        .with_for_update()
    )
    if source is None:
        raise HTTPException(status_code=404, detail="Source record not found")
    if source.version_number != article.current_version_number:
        raise HTTPException(status_code=409, detail="Only sources attached to the current article version can be reviewed")
    if article.status not in {
        "draft", "submitted", "revision_required", "rejected",
        "correction_draft", "correction_submitted", "correction_revision_required",
    }:
        raise HTTPException(status_code=409, detail="Source review is not available in the article's current state")
    if user.id in {article.author_user_id, source.created_by_user_id}:
        raise HTTPException(status_code=403, detail="Source creator and article author cannot independently review this source")

    review = NewsSourceReview(
        source_id=source.id,
        article_id=article.id,
        version_number=source.version_number,
        reviewer_user_id=user.id,
        decision=payload.decision,
        review_method=payload.review_method,
        evidence_note=payload.evidence_note,
        evidence_digest=payload.evidence_digest.lower() if payload.evidence_digest else None,
    )
    db.add(review)
    if payload.decision == "verified":
        source.lifecycle_status = "active"
    elif payload.decision == "disputed":
        source.lifecycle_status = "disputed"
    elif payload.decision == "unavailable":
        source.lifecycle_status = "unavailable"
    add_audit_event(
        db,
        action="news.source_review_recorded",
        resource_type="news_source",
        resource_id=source.id,
        actor_user_id=user.id,
        metadata={
            "article_id": article.id,
            "version": source.version_number,
            "decision": payload.decision,
            "review_method": payload.review_method,
            "evidence_digest_present": payload.evidence_digest is not None,
        },
        request_id=getattr(request.state, "request_id", None),
    )
    db.commit()
    db.refresh(review)
    return NewsSourceReviewResponse(
        id=review.id,
        source_id=review.source_id,
        version_number=review.version_number,
        reviewer_user_id=review.reviewer_user_id,
        decision=review.decision,
        review_method=review.review_method,
        evidence_note=review.evidence_note,
        evidence_digest=review.evidence_digest,
        created_at=review.created_at,
    )


@router.patch(
    "/{article_id}/sources/{source_id}/lifecycle",
    response_model=NewsSourceResponse,
)
def update_news_source_lifecycle(
    article_id: str,
    source_id: str,
    payload: NewsSourceLifecycleUpdate,
    request: Request,
    db: Session = Depends(get_db),
    user: User = Depends(require_permissions("news.source.manage")),
) -> NewsSourceResponse:
    article = _get_article(db, article_id, for_update=True)
    source = db.scalar(
        select(NewsSource)
        .where(NewsSource.id == source_id, NewsSource.article_id == article.id)
        .with_for_update()
    )
    if source is None:
        raise HTTPException(status_code=404, detail="Source record not found")
    previous_status = source.lifecycle_status
    source.lifecycle_status = payload.lifecycle_status
    add_audit_event(
        db,
        action="news.source_lifecycle_updated",
        resource_type="news_source",
        resource_id=source.id,
        actor_user_id=user.id,
        metadata={
            "article_id": article.id,
            "version": source.version_number,
            "previous_status": previous_status,
            "new_status": payload.lifecycle_status,
            "reason": payload.reason,
        },
        request_id=getattr(request.state, "request_id", None),
    )
    db.commit()
    db.refresh(source)
    viewer_roles = active_role_slugs(db, user)
    can_view_source = (
        source.confidentiality_level == "public"
        or source.created_by_user_id == user.id
        or bool(viewer_roles.intersection({"editor_in_chief", "super_admin"}))
    )
    return NewsSourceResponse(
        id=source.id,
        version_number=source.version_number,
        title=source.title if can_view_source else (
            "[منبع ناشناس]" if source.confidentiality_level == "anonymous" else "[منبع محرمانه]"
        ),
        url=source.url if can_view_source else None,
        source_type=source.source_type,
        note=source.note if can_view_source else None,
        created_by_user_id=source.created_by_user_id if can_view_source else None,
        confidentiality_level=source.confidentiality_level,
        lifecycle_status=source.lifecycle_status,
        is_redacted=not can_view_source,
        latest_review_decision=None,
        created_at=source.created_at,
    )


@router.post("/{article_id}/submit", response_model=NewsDraftResponse)
def submit_news_draft(
    article_id: str,
    request: Request,
    db: Session = Depends(get_db),
    user: User = Depends(require_roles(*AUTHOR_ROLES)),
) -> NewsDraftResponse:
    article = _get_article(db, article_id, for_update=True)
    _ensure_owner_or_admin(article, user)
    if article.status not in {"draft", "revision_required", "rejected", "correction_draft", "correction_revision_required"}:
        raise HTTPException(status_code=409, detail="This article cannot be submitted from its current state")
    source_count = db.scalar(
        select(func.count()).select_from(NewsSource).where(
            NewsSource.article_id == article.id,
            NewsSource.version_number == article.current_version_number,
        )
    )
    if not source_count:
        raise HTTPException(status_code=409, detail="At least one traceable source must be attached before submission")
    is_correction = article.published_version_number is not None
    article.status = "correction_submitted" if is_correction else "submitted"
    article.updated_at = utc_now()
    add_audit_event(
        db,
        action="news.correction_submitted" if is_correction else "news.submitted",
        resource_type="news_article",
        resource_id=article.id,
        actor_user_id=user.id,
        metadata={"version": article.current_version_number},
        request_id=getattr(request.state, "request_id", None),
    )
    db.commit()
    db.refresh(article)
    return _draft_response(article)





@router.patch("/{article_id}/risk", response_model=NewsDraftResponse)
def update_news_risk(
    article_id: str,
    payload: NewsRiskUpdate,
    request: Request,
    db: Session = Depends(get_db),
    user: User = Depends(require_roles(*PUBLISH_ROLES)),
) -> NewsDraftResponse:
    article = _get_article(db, article_id, for_update=True)
    if article.status not in {"draft", "revision_required", "rejected", "correction_draft", "correction_revision_required", "correction_rejected"}:
        raise HTTPException(status_code=409, detail="Risk classification can only be changed on an editable, unpublished draft")
    fact_check_exists = db.scalar(
        select(NewsFactCheck.id).where(
            NewsFactCheck.article_id == article.id,
            NewsFactCheck.version_number == article.current_version_number,
        )
    )
    legal_review_exists = db.scalar(
        select(NewsLegalReview.id).where(
            NewsLegalReview.article_id == article.id,
            NewsLegalReview.version_number == article.current_version_number,
        )
    )
    if fact_check_exists or legal_review_exists:
        raise HTTPException(
            status_code=409,
            detail="Risk classification is locked after a version has entered independent review; create a new version first",
        )

    previous_level = article.risk_level
    article.risk_level = payload.risk_level
    article.risk_assessment_note = payload.rationale
    article.updated_at = utc_now()
    add_audit_event(
        db,
        action="news.risk_classification_updated",
        resource_type="news_article",
        resource_id=article.id,
        actor_user_id=user.id,
        metadata={"previous_level": previous_level, "new_level": payload.risk_level},
        request_id=getattr(request.state, "request_id", None),
    )
    db.commit()
    db.refresh(article)
    return _draft_response(article)


@router.post("/{article_id}/fact-check", response_model=NewsFactCheckResponse, status_code=status.HTTP_201_CREATED)
def create_fact_check(
    article_id: str,
    payload: FactCheckDecisionRequest,
    request: Request,
    db: Session = Depends(get_db),
    user: User = Depends(require_roles(*FACT_CHECK_ROLES)),
) -> NewsFactCheckResponse:
    article = _get_article(db, article_id, for_update=True)
    if article.status not in {"submitted", "correction_submitted"}:
        raise HTTPException(status_code=409, detail="Fact-check can only be recorded for a submitted story or correction")
    if article.author_user_id == user.id:
        raise HTTPException(status_code=403, detail="Authors cannot fact-check their own stories")
    source_count = db.scalar(
        select(func.count()).select_from(NewsSource).where(
            NewsSource.article_id == article.id,
            NewsSource.version_number == article.current_version_number,
        )
    ) or 0
    if source_count == 0:
        raise HTTPException(status_code=409, detail="At least one story source must be recorded before fact-check")
    evidence_items = [item.model_dump(mode="json") for item in payload.evidence_items]
    fact_check = NewsFactCheck(
        article_id=article.id,
        version_number=article.current_version_number,
        reviewer_user_id=user.id,
        decision=payload.decision,
        evidence_items=evidence_items,
        note=payload.note,
    )
    db.add(fact_check)
    db.flush()
    add_audit_event(
        db,
        action="news.fact_check_recorded",
        resource_type="news_article",
        resource_id=article.id,
        actor_user_id=user.id,
        metadata={
            "version": article.current_version_number,
            "decision": payload.decision,
            "evidence_count": len(evidence_items),
        },
        request_id=getattr(request.state, "request_id", None),
    )
    db.commit()
    db.refresh(fact_check)
    return NewsFactCheckResponse(
        id=fact_check.id,
        version_number=fact_check.version_number,
        reviewer_user_id=fact_check.reviewer_user_id,
        decision=fact_check.decision,
        evidence_items=evidence_items,
        note=fact_check.note,
        created_at=fact_check.created_at,
    )


@router.post("/{article_id}/legal-review", response_model=NewsLegalReviewResponse, status_code=status.HTTP_201_CREATED)
def create_legal_review(
    article_id: str,
    payload: LegalReviewRequest,
    request: Request,
    db: Session = Depends(get_db),
    user: User = Depends(require_roles(*LEGAL_REVIEW_ROLES)),
) -> NewsLegalReviewResponse:
    article = _get_article(db, article_id, for_update=True)
    if article.status not in {"submitted", "correction_submitted"}:
        raise HTTPException(status_code=409, detail="Legal review can only be recorded for a submitted story or correction")
    if article.author_user_id == user.id:
        raise HTTPException(status_code=403, detail="Authors cannot legally review their own stories")
    fact_check = _require_verified_fact_check(db, article)
    if user.id == fact_check.reviewer_user_id:
        raise HTTPException(status_code=403, detail="Legal reviewer must be independent from the fact-check reviewer")
    legal_review = NewsLegalReview(
        article_id=article.id,
        version_number=article.current_version_number,
        reviewer_user_id=user.id,
        decision=payload.decision,
        areas_reviewed=payload.areas_reviewed,
        rationale=payload.rationale,
    )
    db.add(legal_review)
    db.flush()
    add_audit_event(
        db,
        action="news.legal_review_recorded",
        resource_type="news_article",
        resource_id=article.id,
        actor_user_id=user.id,
        metadata={
            "version": article.current_version_number,
            "decision": payload.decision,
            "areas_reviewed": payload.areas_reviewed,
        },
        request_id=getattr(request.state, "request_id", None),
    )
    db.commit()
    db.refresh(legal_review)
    return NewsLegalReviewResponse(
        id=legal_review.id,
        version_number=legal_review.version_number,
        reviewer_user_id=legal_review.reviewer_user_id,
        decision=legal_review.decision,
        areas_reviewed=legal_review.areas_reviewed,
        rationale=legal_review.rationale,
        created_at=legal_review.created_at,
    )

@router.post("/{article_id}/decision", response_model=NewsDraftResponse)
def decide_news_draft(
    article_id: str,
    payload: EditorialDecisionRequest,
    request: Request,
    db: Session = Depends(get_db),
    user: User = Depends(require_roles(*EDITOR_ROLES)),
) -> NewsDraftResponse:
    article = _get_article(db, article_id, for_update=True)
    if article.status not in {"submitted", "correction_submitted"}:
        raise HTTPException(status_code=409, detail="Only submitted articles or corrections can receive an editorial decision")
    if article.author_user_id == user.id:
        raise HTTPException(status_code=403, detail="Authors cannot make editorial decisions on their own articles")
    if payload.decision == "approved":
        fact_check = _require_verified_fact_check(db, article)
        if fact_check.reviewer_user_id == user.id:
            raise HTTPException(
                status_code=403,
                detail="Editorial approver must be independent from the fact-check reviewer",
            )
        if article.risk_level in {"sensitive", "high"}:
            legal_review = _require_legal_clearance(db, article, fact_check)
            if legal_review.reviewer_user_id == user.id:
                raise HTTPException(
                    status_code=403,
                    detail="Editorial approver must be independent from the legal reviewer",
                )

    db.add(
        NewsApproval(
            article_id=article.id,
            version_number=article.current_version_number,
            approver_user_id=user.id,
            decision=payload.decision,
            note=payload.note,
        )
    )
    is_correction = article.published_version_number is not None
    if payload.decision == "approved":
        article.status = "correction_approved" if is_correction else "approved"
    elif is_correction:
        article.status = "correction_revision_required" if payload.decision == "revision_required" else "correction_rejected"
    else:
        article.status = payload.decision
    article.updated_at = utc_now()
    add_audit_event(
        db,
        action="news.editorial_decision",
        resource_type="news_article",
        resource_id=article.id,
        actor_user_id=user.id,
        metadata={"version": article.current_version_number, "decision": payload.decision},
        request_id=getattr(request.state, "request_id", None),
    )
    db.commit()
    db.refresh(article)
    return _draft_response(article)


@router.post("/{article_id}/publish", response_model=NewsDraftResponse)
def publish_news_article(
    article_id: str,
    request: Request,
    db: Session = Depends(get_db),
    user: User = Depends(require_roles(*PUBLISH_ROLES)),
) -> NewsDraftResponse:
    article = _get_article(db, article_id, for_update=True)
    if article.status not in {"approved", "correction_approved"}:
        raise HTTPException(status_code=409, detail="The current version must be approved before publication")

    is_correction = article.published_version_number is not None
    _ensure_publication_gates(db, article, publisher_user_id=user.id)

    article.status = "published"
    article.published_version_number = article.current_version_number
    article.scheduled_publish_at = None
    article.scheduled_by_user_id = None
    article.published_at = datetime.now(timezone.utc)
    article.updated_at = utc_now()
    _record_lifecycle_event(
        db,
        article=article,
        event_type="correction_published" if is_correction else "published",
        actor_user_id=user.id,
        note="Correction version published." if is_correction else "Approved version published.",
    )
    add_audit_event(
        db,
        action="news.correction_published" if is_correction else "news.published",
        resource_type="news_article",
        resource_id=article.id,
        actor_user_id=user.id,
        metadata={"version": article.current_version_number},
        request_id=getattr(request.state, "request_id", None),
    )
    db.commit()
    db.refresh(article)
    return _draft_response(article)









@router.post("/{article_id}/schedule", response_model=NewsDraftResponse)
def schedule_news_publication(
    article_id: str,
    payload: NewsScheduleRequest,
    request: Request,
    db: Session = Depends(get_db),
    user: User = Depends(require_roles(*PUBLISH_ROLES)),
) -> NewsDraftResponse:
    article = _get_article(db, article_id, for_update=True)
    if article.status != "approved" or article.published_version_number is not None:
        raise HTTPException(status_code=409, detail="Only a newly approved, unpublished version can be scheduled")
    scheduled_at = payload.scheduled_publish_at
    if scheduled_at.tzinfo is None or scheduled_at.utcoffset() is None:
        raise HTTPException(status_code=422, detail="scheduled_publish_at must include a timezone offset")
    scheduled_at = scheduled_at.astimezone(timezone.utc)
    now = datetime.now(timezone.utc)
    if scheduled_at <= now + timedelta(seconds=30):
        raise HTTPException(status_code=422, detail="Scheduled publication must be at least 30 seconds in the future")
    if scheduled_at > now + timedelta(days=365):
        raise HTTPException(status_code=422, detail="Scheduled publication cannot be more than one year ahead")

    _ensure_publication_gates(db, article, publisher_user_id=user.id)
    article.status = "scheduled"
    article.scheduled_publish_at = scheduled_at
    article.scheduled_by_user_id = user.id
    article.updated_at = utc_now()
    _record_lifecycle_event(
        db,
        article=article,
        event_type="scheduled",
        actor_user_id=user.id,
        note=payload.note or "Publication scheduled after all current-version review gates passed.",
        scheduled_for=scheduled_at,
        details={"version": article.current_version_number},
    )
    add_audit_event(
        db,
        action="news.publication_scheduled",
        resource_type="news_article",
        resource_id=article.id,
        actor_user_id=user.id,
        metadata={"version": article.current_version_number, "scheduled_for": scheduled_at.isoformat()},
        request_id=getattr(request.state, "request_id", None),
    )
    db.commit()
    db.refresh(article)
    return _draft_response(article)


@router.post("/{article_id}/schedule/cancel", response_model=NewsDraftResponse)
def cancel_news_schedule(
    article_id: str,
    request: Request,
    db: Session = Depends(get_db),
    user: User = Depends(require_roles(*PUBLISH_ROLES)),
) -> NewsDraftResponse:
    article = _get_article(db, article_id, for_update=True)
    if article.status != "scheduled" or article.scheduled_publish_at is None:
        raise HTTPException(status_code=409, detail="This article has no active publication schedule")
    scheduled_for = article.scheduled_publish_at
    article.status = "approved"
    article.scheduled_publish_at = None
    article.scheduled_by_user_id = None
    article.updated_at = utc_now()
    _record_lifecycle_event(
        db,
        article=article,
        event_type="schedule_cancelled",
        actor_user_id=user.id,
        note="Scheduled publication cancelled.",
        scheduled_for=scheduled_for,
    )
    add_audit_event(
        db,
        action="news.publication_schedule_cancelled",
        resource_type="news_article",
        resource_id=article.id,
        actor_user_id=user.id,
        metadata={"version": article.current_version_number},
        request_id=getattr(request.state, "request_id", None),
    )
    db.commit()
    db.refresh(article)
    return _draft_response(article)


@router.post("/{article_id}/unpublish", response_model=NewsDraftResponse)
def unpublish_news_article(
    article_id: str,
    payload: NewsUnpublishRequest,
    request: Request,
    db: Session = Depends(get_db),
    user: User = Depends(require_roles(*PUBLISH_ROLES)),
) -> NewsDraftResponse:
    article = _get_article(db, article_id, for_update=True)
    if article.status != "published" or article.published_version_number is None:
        raise HTTPException(status_code=409, detail="Only a currently published story can be unpublished")
    previously_published_version = article.published_version_number
    article.status = "unpublished"
    article.scheduled_publish_at = None
    article.scheduled_by_user_id = None
    article.updated_at = utc_now()
    _record_lifecycle_event(
        db,
        article=article,
        event_type="unpublished",
        actor_user_id=user.id,
        note=payload.reason,
        details={"published_version": previously_published_version},
    )
    add_audit_event(
        db,
        action="news.unpublished",
        resource_type="news_article",
        resource_id=article.id,
        actor_user_id=user.id,
        metadata={"published_version": previously_published_version},
        request_id=getattr(request.state, "request_id", None),
    )
    db.commit()
    db.refresh(article)
    return _draft_response(article)


@router.post("/{article_id}/correction", response_model=NewsDraftResponse, status_code=status.HTTP_201_CREATED)
def start_news_correction(
    article_id: str,
    payload: NewsCorrectionCreate,
    request: Request,
    db: Session = Depends(get_db),
    user: User = Depends(require_roles(*PUBLISH_ROLES)),
) -> NewsDraftResponse:
    article = _get_article(db, article_id, for_update=True)
    if article.status != "published" or article.published_version_number is None:
        raise HTTPException(status_code=409, detail="A correction can only start from a currently published story")
    if article.current_version_number != article.published_version_number:
        raise HTTPException(status_code=409, detail="A correction workflow is already open for this story")

    previous_version = article.published_version_number
    previous_version_record = db.scalar(
        select(NewsVersion).where(
            NewsVersion.article_id == article.id,
            NewsVersion.version_number == previous_version,
        )
    )
    if previous_version_record is None:
        raise HTTPException(status_code=409, detail="Published news version is missing")
    next_version = article.current_version_number + 1
    article.title = payload.title
    article.subtitle = payload.subtitle
    article.summary = payload.summary
    article.body = payload.body
    article.current_version_number = next_version
    article.status = "correction_draft"
    article.updated_at = utc_now()
    db.add(
        NewsVersion(
            article_id=article.id,
            version_number=next_version,
            title=payload.title,
            subtitle=payload.subtitle,
            summary=payload.summary,
            body=payload.body,
            content_type=previous_version_record.content_type,
            edit_note="Correction: " + payload.correction_note,
            created_by_user_id=user.id,
        )
    )
    db.flush()
    correction_version = db.scalar(
        select(NewsVersion).where(
            NewsVersion.article_id == article.id,
            NewsVersion.version_number == next_version,
        )
    )
    if correction_version is not None:
        correction_version.tags = list(previous_version_record.tags)
    _record_lifecycle_event(
        db,
        article=article,
        event_type="correction_started",
        actor_user_id=user.id,
        note=payload.correction_note,
        details={
            "previous_public_version": previous_version,
            "correction_version": next_version,
        },
    )
    add_audit_event(
        db,
        action="news.correction_started",
        resource_type="news_article",
        resource_id=article.id,
        actor_user_id=user.id,
        metadata={
            "previous_public_version": previous_version,
            "correction_version": next_version,
        },
        request_id=getattr(request.state, "request_id", None),
    )
    db.commit()
    db.refresh(article)
    return _draft_response(article)


@router.post("/{article_id}/retract", response_model=NewsDraftResponse)
def retract_news_article(
    article_id: str,
    payload: NewsRetractionRequest,
    request: Request,
    db: Session = Depends(get_db),
    user: User = Depends(require_roles(*PUBLISH_ROLES)),
) -> NewsDraftResponse:
    article = _get_article(db, article_id, for_update=True)
    if article.published_version_number is None or article.status in {"retracted", "draft", "submitted", "approved"}:
        raise HTTPException(status_code=409, detail="Only a story with a public version can be retracted")
    public_version = article.published_version_number
    article.status = "retracted"
    article.retracted_at = utc_now()
    article.retraction_note = payload.reason
    article.scheduled_publish_at = None
    article.scheduled_by_user_id = None
    article.updated_at = utc_now()
    _record_lifecycle_event(
        db,
        article=article,
        event_type="retracted",
        actor_user_id=user.id,
        note=payload.reason,
        details={"last_public_version": public_version},
    )
    add_audit_event(
        db,
        action="news.retracted",
        resource_type="news_article",
        resource_id=article.id,
        actor_user_id=user.id,
        metadata={"last_public_version": public_version},
        request_id=getattr(request.state, "request_id", None),
    )
    db.commit()
    db.refresh(article)
    return _draft_response(article)





@router.get("/editorial/lifecycle", response_model=list[NewsDraftResponse])
def list_news_lifecycle_articles(
    article_status: str | None = Query(default=None, alias="status", max_length=40),
    limit: int = Query(default=100, ge=1, le=200),
    db: Session = Depends(get_db),
    user: User = Depends(require_roles(*EDITOR_ROLES)),
) -> list[NewsDraftResponse]:
    lifecycle_states = (
        "scheduled",
        "published",
        "unpublished",
        "retracted",
        "correction_draft",
        "correction_submitted",
        "correction_approved",
        "correction_revision_required",
        "correction_rejected",
    )
    if article_status is not None and article_status not in lifecycle_states:
        raise HTTPException(
            status_code=422,
            detail="Unsupported lifecycle status filter",
        )
    statement = select(NewsArticle).where(
        NewsArticle.status.in_((article_status,) if article_status else lifecycle_states)
    )
    statement = statement.order_by(desc(NewsArticle.updated_at)).limit(limit)
    articles = db.scalars(statement).all()
    return [_draft_response(article) for article in articles]


@router.get("/fact-check/queue", response_model=list[NewsDraftResponse])
def list_fact_check_queue(
    limit: int = Query(default=100, ge=1, le=200),
    db: Session = Depends(get_db),
    user: User = Depends(require_roles(*FACT_CHECK_ROLES)),
) -> list[NewsDraftResponse]:
    articles = db.scalars(
        select(NewsArticle)
        .where(NewsArticle.status.in_(("submitted", "correction_submitted")))
        .order_by(desc(NewsArticle.updated_at))
        .limit(limit)
    ).all()
    queue = []
    for article in articles:
        latest = _latest_fact_check(db, article)
        if latest is None or latest.decision != "verified":
            queue.append(_draft_response(article))
    return queue


@router.get("/legal-review/queue", response_model=list[NewsDraftResponse])
def list_legal_review_queue(
    limit: int = Query(default=100, ge=1, le=200),
    db: Session = Depends(get_db),
    user: User = Depends(require_roles(*LEGAL_REVIEW_ROLES)),
) -> list[NewsDraftResponse]:
    articles = db.scalars(
        select(NewsArticle)
        .where(
            NewsArticle.status.in_(("submitted", "correction_submitted")),
            NewsArticle.risk_level.in_(("sensitive", "high")),
        )
        .order_by(desc(NewsArticle.updated_at))
        .limit(limit)
    ).all()
    queue = []
    for article in articles:
        fact_check = _latest_fact_check(db, article)
        if fact_check is None or fact_check.decision != "verified":
            continue
        latest = _latest_legal_review(db, article)
        if latest is None or latest.decision != "cleared":
            queue.append(_draft_response(article))
    return queue


@router.get("/{article_id}/editorial-detail", response_model=NewsEditorialDetailResponse)
def get_editorial_detail(
    article_id: str,
    db: Session = Depends(get_db),
    user: User = Depends(require_roles(*EDITOR_ROLES)),
) -> NewsEditorialDetailResponse:
    article = _get_article(db, article_id)
    versions = db.scalars(
        select(NewsVersion)
        .where(NewsVersion.article_id == article.id)
        .order_by(NewsVersion.version_number)
    ).all()
    sources = db.scalars(
        select(NewsSource)
        .where(NewsSource.article_id == article.id)
        .order_by(NewsSource.created_at)
    ).all()
    approvals = db.scalars(
        select(NewsApproval)
        .where(NewsApproval.article_id == article.id)
        .order_by(NewsApproval.created_at)
    ).all()
    fact_checks = db.scalars(
        select(NewsFactCheck)
        .where(NewsFactCheck.article_id == article.id)
        .order_by(NewsFactCheck.created_at)
    ).all()
    legal_reviews = db.scalars(
        select(NewsLegalReview)
        .where(NewsLegalReview.article_id == article.id)
        .order_by(NewsLegalReview.created_at)
    ).all()
    lifecycle_events = db.scalars(
        select(NewsLifecycleEvent)
        .where(NewsLifecycleEvent.article_id == article.id)
        .order_by(NewsLifecycleEvent.created_at)
    ).all()
    source_reviews = db.scalars(
        select(NewsSourceReview)
        .where(NewsSourceReview.article_id == article.id)
        .order_by(NewsSourceReview.created_at)
    ).all()
    source_reviews_by_id: dict[str, list[NewsSourceReview]] = {}
    for review in source_reviews:
        source_reviews_by_id.setdefault(review.source_id, []).append(review)

    viewer_roles = active_role_slugs(db, user)
    can_view_all_sources = bool(viewer_roles.intersection({"editor_in_chief", "super_admin"}))
    visible_source_ids = {
        source.id
        for source in sources
        if source.confidentiality_level == "public"
        or source.created_by_user_id == user.id
        or can_view_all_sources
    }
    source_reviews_response = [
        NewsSourceReviewResponse(
            id=review.id,
            source_id=review.source_id,
            version_number=review.version_number,
            reviewer_user_id=review.reviewer_user_id,
            decision=review.decision,
            review_method=review.review_method,
            evidence_note=review.evidence_note,
            evidence_digest=review.evidence_digest,
            created_at=review.created_at,
        )
        for review in source_reviews
        if review.source_id in visible_source_ids
    ]
    return NewsEditorialDetailResponse(
        article=_draft_response(article),
        versions=[
            NewsVersionResponse(
                version_number=version.version_number,
                title=version.title,
                subtitle=version.subtitle,
                summary=version.summary,
                body=version.body,
                edit_note=version.edit_note,
                created_by_user_id=version.created_by_user_id,
                created_at=version.created_at,
            )
            for version in versions
        ],
        sources=[
            NewsSourceResponse(
                id=source.id,
                version_number=source.version_number,
                title=source.title if source.id in visible_source_ids else (
                    "[منبع ناشناس]" if source.confidentiality_level == "anonymous" else "[منبع محرمانه]"
                ),
                url=source.url if source.id in visible_source_ids else None,
                source_type=source.source_type,
                note=source.note if source.id in visible_source_ids else None,
                created_by_user_id=source.created_by_user_id if source.id in visible_source_ids else None,
                confidentiality_level=source.confidentiality_level,
                lifecycle_status=source.lifecycle_status,
                is_redacted=source.id not in visible_source_ids,
                latest_review_decision=(
                    source_reviews_by_id[source.id][-1].decision
                    if source.id in visible_source_ids and source_reviews_by_id.get(source.id)
                    else None
                ),
                created_at=source.created_at,
            )
            for source in sources
        ],
        source_reviews=source_reviews_response,
        approvals=[
            NewsApprovalResponse(
                id=approval.id,
                version_number=approval.version_number,
                approver_user_id=approval.approver_user_id,
                decision=approval.decision,
                note=approval.note,
                created_at=approval.created_at,
            )
            for approval in approvals
        ],
        fact_checks=[
            NewsFactCheckResponse(
                id=record.id,
                version_number=record.version_number,
                reviewer_user_id=record.reviewer_user_id,
                decision=record.decision,
                evidence_items=record.evidence_items,
                note=record.note,
                created_at=record.created_at,
            )
            for record in fact_checks
        ],
        legal_reviews=[
            NewsLegalReviewResponse(
                id=record.id,
                version_number=record.version_number,
                reviewer_user_id=record.reviewer_user_id,
                decision=record.decision,
                areas_reviewed=record.areas_reviewed,
                rationale=record.rationale,
                created_at=record.created_at,
            )
            for record in legal_reviews
        ],
        lifecycle_events=[
            NewsLifecycleEventResponse(
                id=event.id,
                version_number=event.version_number,
                event_type=event.event_type,
                actor_user_id=event.actor_user_id,
                actor_type=event.actor_type,
                note=event.note,
                scheduled_for=event.scheduled_for,
                details_json=event.details_json,
                created_at=event.created_at,
            )
            for event in lifecycle_events
        ],
    )


@router.get("/{article_id}/versions", response_model=list[NewsVersionResponse])
def list_news_versions(
    article_id: str,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
) -> list[NewsVersionResponse]:
    article = _get_article(db, article_id)
    _ensure_owner_or_admin(article, user)
    versions = db.scalars(
        select(NewsVersion)
        .where(NewsVersion.article_id == article.id)
        .order_by(NewsVersion.version_number)
    ).all()
    return [
        NewsVersionResponse(
            version_number=version.version_number,
            title=version.title,
            subtitle=version.subtitle,
            summary=version.summary,
            body=version.body,
            edit_note=version.edit_note,
            created_by_user_id=version.created_by_user_id,
            created_at=version.created_at,
        )
        for version in versions
    ]





@router.get("/public-notice/{slug}", response_model=NewsPublicNoticeResponse)
def get_public_article_notice(
    slug: str,
    db: Session = Depends(get_db),
) -> NewsPublicNoticeResponse:
    article = db.scalar(select(NewsArticle).where(NewsArticle.slug == slug))
    if article is None:
        raise HTTPException(status_code=404, detail="Public notice not found")

    if article.status == "retracted":
        notice_type = "retraction"
        notice_at = article.retracted_at or article.updated_at
        message = "این خبر به‌صورت رسمی توسط تحریریه پس گرفته شده است. محتوای قبلی دیگر به‌عنوان خبر جاری ارائه نمی‌شود."
    elif article.status == "unpublished":
        notice_type = "withdrawal"
        notice_at = article.updated_at
        message = "این خبر در حال حاضر از دسترس عمومی خارج شده است."
    elif article.status in PUBLIC_ARTICLE_STATES and article.published_version_number is not None:
        correction_event = db.scalar(
            select(NewsLifecycleEvent)
            .where(
                NewsLifecycleEvent.article_id == article.id,
                NewsLifecycleEvent.version_number == article.published_version_number,
                NewsLifecycleEvent.event_type == "correction_published",
            )
            .order_by(desc(NewsLifecycleEvent.created_at))
            .limit(1)
        )
        if correction_event is None:
            raise HTTPException(status_code=404, detail="Public notice not found")
        notice_type = "correction"
        notice_at = correction_event.created_at
        message = "نسخهٔ منتشرشدهٔ این خبر پس از انتشار اولیه اصلاح شده است. نسخهٔ نمایش‌داده‌شده، نسخهٔ تأییدشدهٔ فعلی است."
    else:
        raise HTTPException(status_code=404, detail="Public notice not found")

    return NewsPublicNoticeResponse(
        slug=article.slug,
        notice_type=notice_type,
        message=message,
        notice_at=notice_at,
        public_version_number=article.published_version_number,
    )


@router.get(
    "/{slug}/timeline",
    response_model=NewsPublicTimelineResponse,
)
def get_public_news_timeline(
    slug: str,
    db: Session = Depends(get_db),
) -> NewsPublicTimelineResponse:
    """Expose only the publication lifecycle milestones intended for readers.

    Internal notes, actor identities, reviewer decisions and details_json are
    deliberately omitted from the public response.
    """
    article = db.scalar(
        select(NewsArticle).where(NewsArticle.slug == slug)
    )
    if article is None:
        raise HTTPException(status_code=404, detail="Public reporting timeline not found")

    public_event_types = (
        "published",
        "correction_published",
        "unpublished",
        "retracted",
    )
    events = db.scalars(
        select(NewsLifecycleEvent)
        .where(
            NewsLifecycleEvent.article_id == article.id,
            NewsLifecycleEvent.event_type.in_(public_event_types),
        )
        .order_by(desc(NewsLifecycleEvent.created_at), desc(NewsLifecycleEvent.id))
        .limit(50)
    ).all()
    if not events:
        raise HTTPException(status_code=404, detail="Public reporting timeline not found")

    events.reverse()
    publication_count = 0
    items: list[NewsPublicTimelineEventResponse] = []
    public_copy = {
        "correction_published": (
            "انتشار اصلاحیه",
            "نسخهٔ اصلاح‌شده پس از طی فرایند بررسی تحریریه در دسترس عموم قرار گرفت.",
        ),
        "unpublished": (
            "خارج‌شدن از انتشار",
            "این خبر از دسترس عمومی خارج شد.",
        ),
        "retracted": (
            "ابطال خبر",
            "تحریریه این خبر را به‌صورت رسمی پس گرفته است.",
        ),
    }
    for event in events:
        if event.event_type == "published":
            publication_count += 1
            label = "انتشار اولیه" if publication_count == 1 else "انتشار مجدد"
            message = "این خبر پس از طی فرایند تحریریه برای عموم منتشر شد."
        else:
            label, message = public_copy[event.event_type]
        items.append(
            NewsPublicTimelineEventResponse(
                event_type=event.event_type,
                label=label,
                message=message,
                occurred_at=event.created_at,
            )
        )

    return NewsPublicTimelineResponse(slug=article.slug, items=items)


@router.get("/{slug}", response_model=NewsPublicResponse)
def get_published_news(slug: str, db: Session = Depends(get_db)) -> NewsPublicResponse:
    article = db.scalar(
        select(NewsArticle).where(
            NewsArticle.slug == slug,
            NewsArticle.published_version_number.is_not(None),
        )
    )
    if article is None or article.status not in PUBLIC_ARTICLE_STATES:
        raise HTTPException(status_code=404, detail="Published article not found")

    version = db.scalar(
        select(NewsVersion).where(
            NewsVersion.article_id == article.id,
            NewsVersion.version_number == article.published_version_number,
        )
    )
    if version is None:
        raise HTTPException(status_code=404, detail="Published article version not found")
    return _public_response(article, version, db)
