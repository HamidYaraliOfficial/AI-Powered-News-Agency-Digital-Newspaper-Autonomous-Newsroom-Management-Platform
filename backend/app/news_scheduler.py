"""Independent worker that publishes only previously approved scheduled news versions."""

import logging
import time
from datetime import datetime, timezone

from fastapi import HTTPException
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.audit_service import add_audit_event
from app.database import SessionLocal
from app.models import NewsArticle, NewsLifecycleEvent, User, utc_now
from app.news import PUBLISH_ROLES, _ensure_publication_gates, _record_lifecycle_event
from app.config import settings
from app.worker_status import set_worker_heartbeat


logger = logging.getLogger("newsroom.publisher")


def _block_scheduled_article(db: Session, article: NewsArticle, reason: str) -> None:
    scheduled_for = article.scheduled_publish_at
    scheduler_user_id = article.scheduled_by_user_id
    article.status = "approved"
    article.scheduled_publish_at = None
    article.scheduled_by_user_id = None
    article.updated_at = utc_now()
    _record_lifecycle_event(
        db,
        article=article,
        event_type="schedule_blocked",
        actor_user_id=scheduler_user_id,
        actor_type="system",
        note="Scheduled publication was blocked because required review gates no longer pass.",
        scheduled_for=scheduled_for,
        details={"reason": reason, "version": article.current_version_number},
    )
    add_audit_event(
        db,
        action="news.scheduled_publication_blocked",
        resource_type="news_article",
        resource_id=article.id,
        actor_type="system",
        outcome="denied",
        metadata={"reason": reason, "version": article.current_version_number},
    )
    db.commit()


def run_one_due_publication(
    session_factory=SessionLocal,
    *,
    now: datetime | None = None,
) -> bool:
    current_time = now or datetime.now(timezone.utc)
    if current_time.tzinfo is None or current_time.utcoffset() is None:
        raise ValueError("Scheduler clock must be timezone-aware")
    current_time = current_time.astimezone(timezone.utc)

    with session_factory() as db:
        article = db.scalar(
            select(NewsArticle)
            .where(
                NewsArticle.status == "scheduled",
                NewsArticle.scheduled_publish_at.is_not(None),
                NewsArticle.scheduled_publish_at <= current_time,
            )
            .order_by(NewsArticle.scheduled_publish_at.asc())
            .with_for_update(skip_locked=True)
            .limit(1)
        )
        if article is None:
            return False

        scheduled_by = article.scheduled_by_user_id
        if scheduled_by is None:
            _block_scheduled_article(db, article, "scheduler_identity_missing")
            return True

        scheduler_user = db.get(User, scheduled_by)
        if scheduler_user is None or not scheduler_user.is_active:
            _block_scheduled_article(db, article, "scheduler_identity_unavailable")
            return True
        if scheduler_user.role not in PUBLISH_ROLES:
            _block_scheduled_article(db, article, "scheduler_role_no_longer_authorized")
            return True

        try:
            _ensure_publication_gates(
                db,
                article,
                publisher_user_id=scheduler_user.id,
            )
        except HTTPException as exc:
            detail = exc.detail if isinstance(exc.detail, str) else "publication_gate_failed"
            safe_reason = detail[:180]
            _block_scheduled_article(db, article, safe_reason)
            logger.warning(
                "Scheduled publication blocked; article=%s reason=%s",
                article.id,
                safe_reason,
            )
            return True

        scheduled_for = article.scheduled_publish_at
        published_version = article.current_version_number
        article.status = "published"
        article.published_version_number = published_version
        article.published_at = current_time
        article.scheduled_publish_at = None
        article.scheduled_by_user_id = None
        article.updated_at = current_time
        _record_lifecycle_event(
            db,
            article=article,
            event_type="scheduled_publish",
            actor_user_id=scheduler_user.id,
            actor_type="system",
            note="Scheduled publication completed after rechecking the version-bound review gates.",
            scheduled_for=scheduled_for,
            details={
                "version": published_version,
                "scheduled_by_user_id": scheduler_user.id,
            },
        )
        add_audit_event(
            db,
            action="news.scheduled_publication_completed",
            resource_type="news_article",
            resource_id=article.id,
            actor_type="system",
            metadata={
                "version": published_version,
                "scheduled_by_user_id": scheduler_user.id,
            },
        )
        db.commit()
        logger.info(
            "Scheduled article published; article=%s version=%s",
            article.id,
            published_version,
        )
        return True


def main() -> None:
    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s %(levelname)s %(name)s %(message)s",
    )
    logger.info("News publication scheduler started")
    set_worker_heartbeat("news-publisher", "starting")
    while True:
        try:
            processed = run_one_due_publication()
            set_worker_heartbeat("news-publisher", "busy" if processed else "idle")
        except Exception:
            logger.exception("News publication scheduler poll failed")
            set_worker_heartbeat("news-publisher", "error")
            processed = False
        if not processed:
            time.sleep(settings.ai_worker_poll_seconds)


if __name__ == "__main__":
    main()
