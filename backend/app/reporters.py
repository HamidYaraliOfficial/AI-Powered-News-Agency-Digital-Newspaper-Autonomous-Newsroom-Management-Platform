from datetime import datetime

from fastapi import APIRouter, Depends, HTTPException, Query, Request
from sqlalchemy import and_, desc, func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.audit_service import add_audit_event
from app.database import get_db
from app.dependencies import require_roles
from app.models import NewsArticle, NewsVersion, ReporterProfile, User, utc_now
from app.rbac_service import active_role_slugs
from app.schemas import (
    ReporterArticleSummary,
    ReporterProfileAdminResponse,
    ReporterProfileInput,
    ReporterProfileListResponse,
    ReporterProfileManagerInput,
    ReporterProfilePublicResponse,
    ReporterProfileSelfResponse,
)


router = APIRouter(prefix="/api/reporters", tags=["reporters"])

JOURNALIST_ROLES = (
    "reporter",
    "correspondent",
    "investigative_journalist",
    "political_reporter",
    "economic_reporter",
    "technology_reporter",
    "sports_reporter",
    "international_reporter",
    "social_reporter",
    "science_reporter",
    "culture_reporter",
    "photojournalist",
    "video_journalist",
)
JOURNALIST_ROLE_SET = set(JOURNALIST_ROLES)
ADMIN_ROLES = ("editor_in_chief", "super_admin")
PUBLIC_ARTICLE_STATES = (
    "published",
    "correction_draft",
    "correction_submitted",
    "correction_approved",
    "correction_revision_required",
    "correction_rejected",
)


def _require_journalist_account(db: Session, user: User) -> None:
    if not user.is_active or not active_role_slugs(db, user).intersection(JOURNALIST_ROLE_SET):
        raise HTTPException(status_code=403, detail="An active newsroom journalist account is required")


def _validate_profile_slug(db: Session, slug: str, current_profile_id: str | None = None) -> None:
    duplicate = db.scalar(select(ReporterProfile.id).where(ReporterProfile.slug == slug))
    if duplicate is not None and duplicate != current_profile_id:
        raise HTTPException(status_code=409, detail="Reporter profile URL is already in use")


def _normalize_profile_fields(payload: ReporterProfileInput) -> dict:
    expertise = []
    seen = set()
    for raw_item in payload.expertise:
        item = raw_item.strip()
        if item and item.casefold() not in seen:
            expertise.append(item)
            seen.add(item.casefold())
    return {
        "slug": payload.slug.strip(),
        "display_name": payload.display_name.strip(),
        "job_title": payload.job_title.strip() if payload.job_title else None,
        "expertise": expertise[:12],
        "biography": payload.biography.strip() if payload.biography else None,
        "image_url": str(payload.image_url) if payload.image_url else None,
    }


def _profile_self_response(profile: ReporterProfile) -> ReporterProfileSelfResponse:
    return ReporterProfileSelfResponse(
        slug=profile.slug,
        display_name=profile.display_name,
        job_title=profile.job_title,
        expertise=profile.expertise or [],
        biography=profile.biography,
        image_url=profile.image_url,
        is_public=profile.is_public,
        created_at=profile.created_at,
        updated_at=profile.updated_at,
    )


def _published_articles_query(user_id: str):
    return (
        select(NewsArticle, NewsVersion)
        .join(
            NewsVersion,
            and_(
                NewsVersion.article_id == NewsArticle.id,
                NewsVersion.version_number == NewsArticle.published_version_number,
            ),
        )
        .where(
            NewsArticle.author_user_id == user_id,
            NewsArticle.status.in_(PUBLIC_ARTICLE_STATES),
            NewsArticle.published_version_number.is_not(None),
            NewsArticle.published_at.is_not(None),
        )
    )


def _published_article_count(db: Session, user_id: str) -> int:
    return int(
        db.scalar(
            select(func.count(NewsArticle.id)).where(
                NewsArticle.author_user_id == user_id,
                NewsArticle.status.in_(PUBLIC_ARTICLE_STATES),
                NewsArticle.published_version_number.is_not(None),
                NewsArticle.published_at.is_not(None),
            )
        ) or 0
    )


def _public_profile_response(
    db: Session,
    profile: ReporterProfile,
) -> ReporterProfilePublicResponse:
    user = db.get(User, profile.user_id)
    if user is None or not user.is_active or not active_role_slugs(db, user).intersection(JOURNALIST_ROLE_SET):
        raise HTTPException(status_code=404, detail="Reporter profile not found")
    rows = db.execute(
        _published_articles_query(user.id)
        .order_by(desc(NewsArticle.published_at), desc(NewsArticle.id))
        .limit(20)
    ).all()
    return ReporterProfilePublicResponse(
        slug=profile.slug,
        display_name=profile.display_name,
        job_title=profile.job_title,
        expertise=profile.expertise or [],
        image_url=profile.image_url,
        biography=profile.biography,
        article_count=_published_article_count(db, user.id),
        latest_articles=[
            ReporterArticleSummary(
                slug=article.slug,
                title=version.title,
                summary=version.summary,
                published_at=article.published_at,
            )
            for article, version in rows
        ],
    )


def _profile_admin_response(db: Session, profile: ReporterProfile) -> ReporterProfileAdminResponse:
    user = db.get(User, profile.user_id)
    if user is None:
        raise HTTPException(status_code=404, detail="Reporter account not found")
    return ReporterProfileAdminResponse(
        slug=profile.slug,
        display_name=profile.display_name,
        job_title=profile.job_title,
        expertise=profile.expertise or [],
        biography=profile.biography,
        image_url=profile.image_url,
        is_public=profile.is_public,
        created_at=profile.created_at,
        updated_at=profile.updated_at,
        user_id=user.id,
        email=user.email,
    )


def _apply_profile_fields(profile: ReporterProfile, fields: dict) -> None:
    for key, value in fields.items():
        setattr(profile, key, value)
    profile.updated_at = utc_now()


def _commit_profile(db: Session, request: Request, profile: ReporterProfile, action: str, actor: User, metadata: dict):
    try:
        add_audit_event(
            db,
            action=action,
            resource_type="reporter_profile",
            resource_id=profile.id,
            actor_user_id=actor.id,
            metadata=metadata,
            request_id=getattr(request.state, "request_id", None),
        )
        db.commit()
    except IntegrityError as exc:
        db.rollback()
        raise HTTPException(status_code=409, detail="Reporter profile slug or account is already in use") from exc
    db.refresh(profile)


@router.get("", response_model=list[ReporterProfileListResponse])
def list_public_reporters(
    q: str | None = Query(default=None, min_length=1, max_length=120),
    db: Session = Depends(get_db),
) -> list[ReporterProfileListResponse]:
    statement = (
        select(ReporterProfile)
        .join(User, User.id == ReporterProfile.user_id)
        .where(ReporterProfile.is_public.is_(True), User.is_active.is_(True))
        .order_by(ReporterProfile.display_name, ReporterProfile.slug)
    )
    if q:
        pattern = "%" + q.strip() + "%"
        statement = statement.where(
            ReporterProfile.display_name.ilike(pattern)
            | ReporterProfile.job_title.ilike(pattern)
            | ReporterProfile.biography.ilike(pattern)
        )
    profiles = db.scalars(statement.limit(100)).all()
    results: list[ReporterProfileListResponse] = []
    for profile in profiles:
        user = db.get(User, profile.user_id)
        if user is None or not active_role_slugs(db, user).intersection(JOURNALIST_ROLE_SET):
            continue
        results.append(
            ReporterProfileListResponse(
                slug=profile.slug,
                display_name=profile.display_name,
                job_title=profile.job_title,
                expertise=profile.expertise or [],
                image_url=profile.image_url,
                article_count=_published_article_count(db, user.id),
            )
        )
    return results


@router.get("/manage", response_model=list[ReporterProfileAdminResponse])
def list_reporter_profiles_for_admin(
    db: Session = Depends(get_db),
    user: User = Depends(require_roles(*ADMIN_ROLES)),
) -> list[ReporterProfileAdminResponse]:
    profiles = db.scalars(
        select(ReporterProfile).order_by(desc(ReporterProfile.updated_at))
    ).all()
    return [_profile_admin_response(db, profile) for profile in profiles]


@router.get("/me", response_model=ReporterProfileSelfResponse)
def get_my_reporter_profile(
    db: Session = Depends(get_db),
    user: User = Depends(require_roles(*JOURNALIST_ROLES)),
) -> ReporterProfileSelfResponse:
    _require_journalist_account(db, user)
    profile = db.scalar(select(ReporterProfile).where(ReporterProfile.user_id == user.id))
    if profile is None:
        raise HTTPException(status_code=404, detail="Reporter profile has not been created")
    return _profile_self_response(profile)


@router.put("/me", response_model=ReporterProfileSelfResponse)
def upsert_my_reporter_profile(
    payload: ReporterProfileInput,
    request: Request,
    db: Session = Depends(get_db),
    user: User = Depends(require_roles(*JOURNALIST_ROLES)),
) -> ReporterProfileSelfResponse:
    _require_journalist_account(db, user)
    fields = _normalize_profile_fields(payload)
    profile = db.scalar(select(ReporterProfile).where(ReporterProfile.user_id == user.id))
    _validate_profile_slug(db, fields["slug"], profile.id if profile else None)
    if profile is None:
        profile = ReporterProfile(user_id=user.id, is_public=False, **fields)
        db.add(profile)
        action = "reporter.profile.created"
    else:
        _apply_profile_fields(profile, fields)
        # Any self-service edit returns the profile to moderation; owners cannot publish their own changes.
        profile.is_public = False
        action = "reporter.profile.updated_pending_review"
    _commit_profile(
        db,
        request,
        profile,
        action,
        user,
        {"is_public": profile.is_public, "self_service": True},
    )
    return _profile_self_response(profile)


@router.put("/manage/{user_id}", response_model=ReporterProfileAdminResponse)
def upsert_reporter_profile_as_admin(
    user_id: str,
    payload: ReporterProfileManagerInput,
    request: Request,
    db: Session = Depends(get_db),
    user: User = Depends(require_roles(*ADMIN_ROLES)),
) -> ReporterProfileAdminResponse:
    target = db.get(User, user_id)
    if target is None or not target.is_active:
        raise HTTPException(status_code=404, detail="Active newsroom account not found")
    _require_journalist_account(db, target)
    fields = _normalize_profile_fields(payload)
    profile = db.scalar(select(ReporterProfile).where(ReporterProfile.user_id == target.id))
    _validate_profile_slug(db, fields["slug"], profile.id if profile else None)
    if profile is None:
        profile = ReporterProfile(user_id=target.id, is_public=payload.is_public, **fields)
        db.add(profile)
        action = "reporter.profile.created_by_admin"
    else:
        _apply_profile_fields(profile, fields)
        profile.is_public = payload.is_public
        action = "reporter.profile.moderated_by_admin"
    _commit_profile(
        db,
        request,
        profile,
        action,
        user,
        {"is_public": profile.is_public, "target_user_id": target.id},
    )
    return _profile_admin_response(db, profile)


@router.get("/{slug}", response_model=ReporterProfilePublicResponse)
def get_public_reporter_profile(
    slug: str,
    db: Session = Depends(get_db),
) -> ReporterProfilePublicResponse:
    profile = db.scalar(
        select(ReporterProfile)
        .join(User, User.id == ReporterProfile.user_id)
        .where(
            ReporterProfile.slug == slug,
            ReporterProfile.is_public.is_(True),
            User.is_active.is_(True),
        )
    )
    if profile is None:
        raise HTTPException(status_code=404, detail="Reporter profile not found")
    return _public_profile_response(db, profile)
