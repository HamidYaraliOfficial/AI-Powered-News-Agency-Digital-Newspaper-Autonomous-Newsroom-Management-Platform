from fastapi import APIRouter, Depends, HTTPException, Request, status
from sqlalchemy import and_, desc, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.audit_service import add_audit_event
from app.database import get_db
from app.dependencies import get_current_user
from app.models import NewsArticle, NewsVersion, User, UserSavedArticle, utc_now
from app.schemas import SavedNewsItemResponse, SavedNewsStatusResponse


router = APIRouter(prefix="/api/account/saved-news", tags=["saved-news"])

PUBLIC_STATES = (
    "published",
    "correction_draft",
    "correction_submitted",
    "correction_approved",
    "correction_revision_required",
    "correction_rejected",
)


def _public_saved_article(db: Session, article: NewsArticle, saved_at):
    if (
        article.status not in PUBLIC_STATES
        or article.published_version_number is None
        or article.published_at is None
    ):
        raise HTTPException(status_code=404, detail="Published article not found")

    version = db.scalar(
        select(NewsVersion).where(
            NewsVersion.article_id == article.id,
            NewsVersion.version_number == article.published_version_number,
        )
    )
    if version is None:
        raise HTTPException(status_code=404, detail="Published article version not found")

    return SavedNewsItemResponse(
        id=article.id,
        slug=article.slug,
        title=version.title,
        subtitle=version.subtitle,
        summary=version.summary,
        category_id=article.category_id,
        published_at=article.published_at,
        version_number=version.version_number,
        saved_at=saved_at,
    )


@router.get("", response_model=list[SavedNewsItemResponse])
def list_saved_news(
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
) -> list[SavedNewsItemResponse]:
    rows = db.execute(
        select(UserSavedArticle, NewsArticle)
        .join(NewsArticle, NewsArticle.id == UserSavedArticle.article_id)
        .where(
            UserSavedArticle.user_id == user.id,
            NewsArticle.status.in_(PUBLIC_STATES),
            NewsArticle.published_version_number.is_not(None),
            NewsArticle.published_at.is_not(None),
        )
        .order_by(desc(UserSavedArticle.saved_at), desc(UserSavedArticle.id))
    ).all()

    results: list[SavedNewsItemResponse] = []
    for saved, article in rows:
        try:
            results.append(_public_saved_article(db, article, saved.saved_at))
        except HTTPException:
            # A stale bookmark is hidden if its public article version is gone.
            continue
    return results


@router.get("/{slug}/status", response_model=SavedNewsStatusResponse)
def saved_news_status(
    slug: str,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
) -> SavedNewsStatusResponse:
    article = db.scalar(select(NewsArticle).where(NewsArticle.slug == slug))
    if article is None:
        raise HTTPException(status_code=404, detail="Article not found")
    if (
        article.status not in PUBLIC_STATES
        or article.published_version_number is None
        or article.published_at is None
    ):
        return SavedNewsStatusResponse(
            saved=False,
            saved_at=None,
            message="This story is not currently available to the public.",
        )

    saved = db.scalar(
        select(UserSavedArticle).where(
            UserSavedArticle.user_id == user.id,
            UserSavedArticle.article_id == article.id,
        )
    )
    return SavedNewsStatusResponse(
        saved=saved is not None,
        saved_at=saved.saved_at if saved else None,
        message="Saved to your reading list." if saved else "Not saved.",
    )


@router.post("/{slug}", response_model=SavedNewsStatusResponse)
def save_news_article(
    slug: str,
    request: Request,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
) -> SavedNewsStatusResponse:
    article = db.scalar(select(NewsArticle).where(NewsArticle.slug == slug).with_for_update())
    if article is None:
        raise HTTPException(status_code=404, detail="Published article not found")
    if (
        article.status not in PUBLIC_STATES
        or article.published_version_number is None
        or article.published_at is None
    ):
        raise HTTPException(status_code=404, detail="Published article not found")

    existing = db.scalar(
        select(UserSavedArticle).where(
            UserSavedArticle.user_id == user.id,
            UserSavedArticle.article_id == article.id,
        )
    )
    if existing is not None:
        return SavedNewsStatusResponse(
            saved=True,
            saved_at=existing.saved_at,
            message="Story is already in your reading list.",
        )

    saved = UserSavedArticle(
        user_id=user.id,
        article_id=article.id,
        saved_at=utc_now(),
    )
    db.add(saved)
    try:
        db.flush()
    except IntegrityError:
        db.rollback()
        existing = db.scalar(
            select(UserSavedArticle).where(
                UserSavedArticle.user_id == user.id,
                UserSavedArticle.article_id == article.id,
            )
        )
        if existing is not None:
            return SavedNewsStatusResponse(
                saved=True,
                saved_at=existing.saved_at,
                message="Story is already in your reading list.",
            )
        raise
    add_audit_event(
        db,
        action="reader.article_saved",
        resource_type="news_article",
        resource_id=article.id,
        actor_user_id=user.id,
        metadata={"slug": article.slug, "public_version": article.published_version_number},
        request_id=getattr(request.state, "request_id", None),
    )
    db.commit()
    db.refresh(saved)
    return SavedNewsStatusResponse(
        saved=True,
        saved_at=saved.saved_at,
        message="Story saved to your reading list.",
    )


@router.delete("/{slug}", response_model=SavedNewsStatusResponse)
def unsave_news_article(
    slug: str,
    request: Request,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
) -> SavedNewsStatusResponse:
    article = db.scalar(select(NewsArticle).where(NewsArticle.slug == slug))
    if article is None:
        raise HTTPException(status_code=404, detail="Article not found")

    saved = db.scalar(
        select(UserSavedArticle).where(
            UserSavedArticle.user_id == user.id,
            UserSavedArticle.article_id == article.id,
        ).with_for_update()
    )
    if saved is not None:
        db.delete(saved)
        add_audit_event(
            db,
            action="reader.article_unsaved",
            resource_type="news_article",
            resource_id=article.id,
            actor_user_id=user.id,
            metadata={"slug": article.slug},
            request_id=getattr(request.state, "request_id", None),
        )
        db.commit()

    return SavedNewsStatusResponse(
        saved=False,
        saved_at=None,
        message="Story removed from your reading list.",
    )
