from datetime import datetime, timezone

from fastapi import APIRouter, Depends, HTTPException, Query, Request
from sqlalchemy import and_, desc, select
from sqlalchemy.orm import Session

from app.audit_service import add_audit_event
from app.database import get_db
from app.dependencies import require_roles
from app.models import BreakingNewsItem, NewsArticle, NewsVersion, User, utc_now
from app.schemas import (
    BreakingNewsAdminResponse,
    BreakingNewsCreate,
    BreakingNewsPublicItem,
    BreakingNewsUpdate,
)


router = APIRouter(prefix="/api/breaking-news", tags=["breaking-news"])
ADMIN_ROLES = ("editor_in_chief", "super_admin")
PUBLIC_STATES = (
    "published",
    "correction_draft",
    "correction_submitted",
    "correction_approved",
    "correction_revision_required",
    "correction_rejected",
)


def _article_and_version(db: Session, article_id: str):
    row = db.execute(
        select(NewsArticle, NewsVersion)
        .join(
            NewsVersion,
            and_(
                NewsVersion.article_id == NewsArticle.id,
                NewsVersion.version_number == NewsArticle.published_version_number,
            ),
        )
        .where(
            NewsArticle.id == article_id,
            NewsArticle.status.in_(PUBLIC_STATES),
            NewsArticle.published_version_number.is_not(None),
            NewsArticle.published_at.is_not(None),
        )
    ).first()
    if row is None:
        raise HTTPException(
            status_code=422,
            detail="Breaking news can only reference an article with a current public published version",
        )
    return row


def _admin_response(db: Session, item: BreakingNewsItem) -> BreakingNewsAdminResponse:
    article = db.get(NewsArticle, item.article_id)
    if article is None:
        raise HTTPException(status_code=404, detail="Breaking news article not found")
    version = db.scalar(
        select(NewsVersion).where(
            NewsVersion.article_id == article.id,
            NewsVersion.version_number == article.published_version_number,
        )
    ) if article.published_version_number is not None else None
    return BreakingNewsAdminResponse(
        id=item.id,
        article_id=article.id,
        article_slug=article.slug,
        article_title=version.title if version else article.title,
        priority=item.priority,
        is_active=item.is_active,
        starts_at=item.starts_at,
        ends_at=item.ends_at,
        internal_note=item.internal_note,
        created_at=item.created_at,
        updated_at=item.updated_at,
    )


@router.get("", response_model=list[BreakingNewsPublicItem])
def list_public_breaking_news(
    limit: int = Query(default=5, ge=1, le=20),
    db: Session = Depends(get_db),
) -> list[BreakingNewsPublicItem]:
    now = utc_now()
    rows = db.execute(
        select(BreakingNewsItem, NewsArticle, NewsVersion)
        .join(NewsArticle, NewsArticle.id == BreakingNewsItem.article_id)
        .join(
            NewsVersion,
            and_(
                NewsVersion.article_id == NewsArticle.id,
                NewsVersion.version_number == NewsArticle.published_version_number,
            ),
        )
        .where(
            BreakingNewsItem.is_active.is_(True),
            BreakingNewsItem.starts_at <= now,
            (BreakingNewsItem.ends_at.is_(None) | (BreakingNewsItem.ends_at > now)),
            NewsArticle.status.in_(PUBLIC_STATES),
            NewsArticle.published_version_number.is_not(None),
            NewsArticle.published_at.is_not(None),
        )
        .order_by(
            desc(BreakingNewsItem.priority == "critical"),
            desc(BreakingNewsItem.priority == "urgent"),
            desc(BreakingNewsItem.priority == "important"),
            desc(BreakingNewsItem.starts_at),
        )
        .limit(limit)
    ).all()
    return [
        BreakingNewsPublicItem(
            id=item.id,
            slug=article.slug,
            title=version.title,
            summary=version.summary,
            priority=item.priority,
            starts_at=item.starts_at,
            ends_at=item.ends_at,
            published_at=article.published_at,
        )
        for item, article, version in rows
    ]


@router.get("/manage", response_model=list[BreakingNewsAdminResponse])
def list_breaking_news_for_admin(
    include_inactive: bool = True,
    db: Session = Depends(get_db),
    user: User = Depends(require_roles(*ADMIN_ROLES)),
) -> list[BreakingNewsAdminResponse]:
    statement = select(BreakingNewsItem).order_by(
        desc(BreakingNewsItem.is_active),
        desc(BreakingNewsItem.created_at),
    )
    if not include_inactive:
        statement = statement.where(BreakingNewsItem.is_active.is_(True))
    items = db.scalars(statement.limit(200)).all()
    return [_admin_response(db, item) for item in items]


@router.post("", response_model=BreakingNewsAdminResponse, status_code=201)
def create_breaking_news(
    payload: BreakingNewsCreate,
    request: Request,
    db: Session = Depends(get_db),
    user: User = Depends(require_roles(*ADMIN_ROLES)),
) -> BreakingNewsAdminResponse:
    _article_and_version(db, payload.article_id)
    now = utc_now()
    starts_at = payload.starts_at or now
    if starts_at.tzinfo is None:
        raise HTTPException(status_code=422, detail="Breaking-news start time must include a timezone")
    if payload.ends_at is not None and payload.ends_at.tzinfo is None:
        raise HTTPException(status_code=422, detail="Breaking-news end time must include a timezone")
    if payload.ends_at is not None and payload.ends_at <= starts_at:
        raise HTTPException(status_code=422, detail="Breaking-news end time must be after its start time")
    item = BreakingNewsItem(
        article_id=payload.article_id,
        priority=payload.priority,
        is_active=True,
        starts_at=starts_at,
        ends_at=payload.ends_at,
        internal_note=payload.internal_note,
        created_by_user_id=user.id,
        updated_by_user_id=user.id,
        created_at=now,
        updated_at=now,
    )
    db.add(item)
    db.flush()
    add_audit_event(
        db,
        action="breaking_news.created",
        resource_type="breaking_news",
        resource_id=item.id,
        actor_user_id=user.id,
        metadata={"article_id": item.article_id, "priority": item.priority, "starts_at": item.starts_at.isoformat(), "ends_at": item.ends_at.isoformat() if item.ends_at else None},
        request_id=getattr(request.state, "request_id", None),
    )
    db.commit()
    db.refresh(item)
    return _admin_response(db, item)


@router.patch("/{item_id}", response_model=BreakingNewsAdminResponse)
def _utc_datetime(value: datetime | None) -> datetime | None:
    if value is None:
        return None
    if value.tzinfo is None or value.utcoffset() is None:
        return value.replace(tzinfo=timezone.utc)
    return value.astimezone(timezone.utc)


def update_breaking_news(
    item_id: str,
    payload: BreakingNewsUpdate,
    request: Request,
    db: Session = Depends(get_db),
    user: User = Depends(require_roles(*ADMIN_ROLES)),
) -> BreakingNewsAdminResponse:
    item = db.get(BreakingNewsItem, item_id)
    if item is None:
        raise HTTPException(status_code=404, detail="Breaking-news item not found")
    changes = payload.model_dump(exclude_unset=True)
    if "ends_at" in changes and changes["ends_at"] is not None and changes["ends_at"].tzinfo is None:
        raise HTTPException(status_code=422, detail="Breaking-news end time must include a timezone")
    if "starts_at" in changes and changes["starts_at"] is not None and changes["starts_at"].tzinfo is None:
        raise HTTPException(status_code=422, detail="Breaking-news start time must include a timezone")
    next_start = _utc_datetime(changes.get("starts_at", item.starts_at))
    next_end = _utc_datetime(changes.get("ends_at", item.ends_at))
    if next_end is not None and next_start is not None and next_end <= next_start:
        raise HTTPException(status_code=422, detail="Breaking-news end time must be after its start time")
    if "priority" in changes and changes["priority"] is not None:
        changes["priority"] = str(changes["priority"])
    for field, value in changes.items():
        setattr(item, field, value)
    item.updated_by_user_id = user.id
    item.updated_at = utc_now()
    add_audit_event(
        db,
        action="breaking_news.updated",
        resource_type="breaking_news",
        resource_id=item.id,
        actor_user_id=user.id,
        metadata={"changed_fields": sorted(changes), "is_active": item.is_active, "priority": item.priority},
        request_id=getattr(request.state, "request_id", None),
    )
    db.commit()
    db.refresh(item)
    return _admin_response(db, item)


@router.delete("/{item_id}", response_model=BreakingNewsAdminResponse)
def deactivate_breaking_news(
    item_id: str,
    request: Request,
    db: Session = Depends(get_db),
    user: User = Depends(require_roles(*ADMIN_ROLES)),
) -> BreakingNewsAdminResponse:
    item = db.get(BreakingNewsItem, item_id)
    if item is None:
        raise HTTPException(status_code=404, detail="Breaking-news item not found")
    item.is_active = False
    item.updated_by_user_id = user.id
    item.updated_at = utc_now()
    add_audit_event(
        db,
        action="breaking_news.deactivated",
        resource_type="breaking_news",
        resource_id=item.id,
        actor_user_id=user.id,
        metadata={"article_id": item.article_id, "priority": item.priority},
        request_id=getattr(request.state, "request_id", None),
    )
    db.commit()
    db.refresh(item)
    return _admin_response(db, item)
