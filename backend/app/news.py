from datetime import datetime, timezone

from fastapi import APIRouter, Depends, HTTPException, Query, Request, status
from sqlalchemy import and_, desc, func, select
from sqlalchemy.orm import Session

from app.database import get_db
from app.audit_service import add_audit_event
from app.dependencies import get_current_user, require_roles
from app.models import NewsApproval, NewsArticle, NewsCategory, NewsSource, NewsVersion, User, utc_now
from app.schemas import (
    EditorialDecisionRequest,
    NewsDraftCreate,
    NewsDraftResponse,
    NewsDraftUpdate,
    NewsEditorialDetailResponse,
    NewsSourceResponse,
    NewsApprovalResponse,
    NewsCategoryCreate,
    NewsCategoryResponse,
    NewsPublicResponse,
    NewsSourceCreate,
    NewsVersionResponse,
)


router = APIRouter(prefix="/api/news", tags=["news"])

AUTHOR_ROLES = ("reporter", "section_editor", "editor_in_chief", "super_admin")
EDITOR_ROLES = ("section_editor", "editor_in_chief", "super_admin")
PUBLISH_ROLES = ("editor_in_chief", "super_admin")


def _draft_response(article: NewsArticle) -> NewsDraftResponse:
    return NewsDraftResponse(
        id=article.id,
        slug=article.slug,
        title=article.title,
        subtitle=article.subtitle,
        summary=article.summary,
        body=article.body,
        status=article.status,
        current_version_number=article.current_version_number,
        published_version_number=article.published_version_number,
        author_user_id=article.author_user_id,
        created_at=article.created_at,
        updated_at=article.updated_at,
    )


def _public_response(article: NewsArticle, version: NewsVersion) -> NewsPublicResponse:
    if article.published_at is None:
        raise HTTPException(status_code=404, detail="Published article not found")
    return NewsPublicResponse(
        id=article.id,
        slug=article.slug,
        title=version.title,
        subtitle=version.subtitle,
        summary=version.summary,
        body=version.body,
        category_id=article.category_id,
        published_at=article.published_at,
        author_user_id=article.author_user_id,
        version_number=version.version_number,
    )


def _get_article(db: Session, article_id: str) -> NewsArticle:
    article = db.get(NewsArticle, article_id)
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
            NewsArticle.status == "published",
            NewsArticle.published_version_number.is_not(None),
        )
        .order_by(desc(NewsArticle.published_at))
        .offset(offset)
        .limit(limit)
    )
    if category_id:
        statement = statement.where(NewsArticle.category_id == category_id)
    rows = db.execute(statement).all()
    return [_public_response(article, version) for article, version in rows]




@router.get("/categories", response_model=list[NewsCategoryResponse])
def list_categories(db: Session = Depends(get_db)) -> list[NewsCategoryResponse]:
    categories = db.scalars(
        select(NewsCategory)
        .where(NewsCategory.is_active.is_(True))
        .order_by(NewsCategory.display_order, NewsCategory.name)
    ).all()
    return [
        NewsCategoryResponse(
            id=category.id,
            name=category.name,
            slug=category.slug,
            description=category.description,
            display_order=category.display_order,
        )
        for category in categories
    ]


@router.post("/categories", response_model=NewsCategoryResponse, status_code=status.HTTP_201_CREATED)
def create_category(
    payload: NewsCategoryCreate,
    db: Session = Depends(get_db),
    user: User = Depends(require_roles("super_admin")),
) -> NewsCategoryResponse:
    if db.scalar(select(NewsCategory.id).where(NewsCategory.slug == payload.slug)):
        raise HTTPException(status_code=409, detail="This category slug is already in use")
    category = NewsCategory(
        name=payload.name,
        slug=payload.slug,
        description=payload.description,
        display_order=payload.display_order,
        is_active=True,
    )
    db.add(category)
    db.commit()
    db.refresh(category)
    return NewsCategoryResponse(
        id=category.id,
        name=category.name,
        slug=category.slug,
        description=category.description,
        display_order=category.display_order,
    )




@router.get("/editorial/queue", response_model=list[NewsDraftResponse])
def list_editorial_queue(
    queue_status: str = Query(default="submitted", alias="status"),
    db: Session = Depends(get_db),
    user: User = Depends(require_roles(*EDITOR_ROLES)),
) -> list[NewsDraftResponse]:
    if queue_status not in {"submitted", "approved"}:
        raise HTTPException(status_code=422, detail="Queue status must be submitted or approved")
    articles = db.scalars(
        select(NewsArticle)
        .where(NewsArticle.status == queue_status)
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
            edit_note=payload.edit_note,
            created_by_user_id=user.id,
        )
    )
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
    article = _get_article(db, article_id)
    _ensure_owner_or_admin(article, user)
    if article.status not in {"draft", "revision_required", "rejected"}:
        raise HTTPException(status_code=409, detail="Only editable drafts can be changed")

    changes = payload.model_dump(exclude_unset=True)
    edit_note = changes.pop("edit_note", "Content update")
    if not changes:
        raise HTTPException(status_code=422, detail="At least one content field must be provided")
    if "category_id" in changes:
        _ensure_category(db, changes["category_id"])

    for field, value in changes.items():
        setattr(article, field, value)

    next_version = article.current_version_number + 1
    article.current_version_number = next_version
    article.status = "draft"
    article.updated_at = utc_now()
    db.add(
        NewsVersion(
            article_id=article.id,
            version_number=next_version,
            title=article.title,
            subtitle=article.subtitle,
            summary=article.summary,
            body=article.body,
            edit_note=edit_note,
            created_by_user_id=user.id,
        )
    )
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
    article = _get_article(db, article_id)
    _ensure_owner_or_admin(article, user)
    if article.status in {"published", "retracted"}:
        raise HTTPException(status_code=409, detail="Sources for published stories require a correction workflow")
    source = NewsSource(
        article_id=article.id,
        title=payload.title,
        url=str(payload.url),
        source_type=payload.source_type,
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
        "title": source.title,
        "url": source.url,
        "source_type": source.source_type,
        "note": source.note,
        "created_at": source.created_at,
    }


@router.post("/{article_id}/submit", response_model=NewsDraftResponse)
def submit_news_draft(
    article_id: str,
    request: Request,
    db: Session = Depends(get_db),
    user: User = Depends(require_roles(*AUTHOR_ROLES)),
) -> NewsDraftResponse:
    article = _get_article(db, article_id)
    _ensure_owner_or_admin(article, user)
    if article.status not in {"draft", "revision_required", "rejected"}:
        raise HTTPException(status_code=409, detail="This article cannot be submitted from its current state")
    source_count = db.scalar(
        select(func.count()).select_from(NewsSource).where(NewsSource.article_id == article.id)
    )
    if not source_count:
        raise HTTPException(status_code=409, detail="At least one traceable source must be attached before submission")
    article.status = "submitted"
    article.updated_at = utc_now()
    add_audit_event(
        db,
        action="news.submitted",
        resource_type="news_article",
        resource_id=article.id,
        actor_user_id=user.id,
        metadata={"version": article.current_version_number},
        request_id=getattr(request.state, "request_id", None),
    )
    db.commit()
    db.refresh(article)
    return _draft_response(article)


@router.post("/{article_id}/decision", response_model=NewsDraftResponse)
def decide_news_draft(
    article_id: str,
    payload: EditorialDecisionRequest,
    request: Request,
    db: Session = Depends(get_db),
    user: User = Depends(require_roles(*EDITOR_ROLES)),
) -> NewsDraftResponse:
    article = _get_article(db, article_id)
    if article.status != "submitted":
        raise HTTPException(status_code=409, detail="Only submitted articles can receive an editorial decision")
    if article.author_user_id == user.id:
        raise HTTPException(status_code=403, detail="Authors cannot make editorial decisions on their own articles")

    db.add(
        NewsApproval(
            article_id=article.id,
            version_number=article.current_version_number,
            approver_user_id=user.id,
            decision=payload.decision,
            note=payload.note,
        )
    )
    if payload.decision == "approved":
        article.status = "approved"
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
    article = _get_article(db, article_id)
    if article.status != "approved":
        raise HTTPException(status_code=409, detail="The article must be approved before publication")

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

    article.status = "published"
    article.published_version_number = article.current_version_number
    article.published_at = datetime.now(timezone.utc)
    article.updated_at = utc_now()
    add_audit_event(
        db,
        action="news.published",
        resource_type="news_article",
        resource_id=article.id,
        actor_user_id=user.id,
        metadata={"version": article.current_version_number},
        request_id=getattr(request.state, "request_id", None),
    )
    db.commit()
    db.refresh(article)
    return _draft_response(article)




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
                title=source.title,
                url=source.url,
                source_type=source.source_type,
                note=source.note,
                created_by_user_id=source.created_by_user_id,
                created_at=source.created_at,
            )
            for source in sources
        ],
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


@router.get("/{slug}", response_model=NewsPublicResponse)
def get_published_news(slug: str, db: Session = Depends(get_db)) -> NewsPublicResponse:
    article = db.scalar(
        select(NewsArticle).where(
            NewsArticle.slug == slug,
            NewsArticle.status == "published",
            NewsArticle.published_version_number.is_not(None),
        )
    )
    if article is None:
        raise HTTPException(status_code=404, detail="Published article not found")

    version = db.scalar(
        select(NewsVersion).where(
            NewsVersion.article_id == article.id,
            NewsVersion.version_number == article.published_version_number,
        )
    )
    if version is None:
        raise HTTPException(status_code=404, detail="Published article version not found")
    return _public_response(article, version)
