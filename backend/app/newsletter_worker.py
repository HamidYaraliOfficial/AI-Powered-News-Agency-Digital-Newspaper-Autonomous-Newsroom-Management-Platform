"""Leased, retryable worker for opt-in newsletter campaigns."""

import logging
import secrets
import time
from datetime import datetime, timedelta, timezone
from typing import Callable
from urllib.parse import quote

from cryptography.fernet import InvalidToken
from sqlalchemy import and_, desc, func, or_, select
from sqlalchemy.orm import Session

from app.config import settings
from app.database import SessionLocal
from app.email_service import EmailDeliveryError, send_email
from app.models import (
    NewsletterCampaign,
    NewsletterCampaignDelivery,
    NewsletterSubscription,
    NewsArticle,
    NewsVersion,
    utc_now,
)
from app.newsletter import _decrypt_email, _newsletter_cipher, _token_digest


logger = logging.getLogger("newsroom.newsletter_worker")
PUBLIC_STATES = {
    "published", "correction_draft", "correction_submitted", "correction_approved",
    "correction_revision_required", "correction_rejected",
}
MAX_ATTEMPTS = 5
LEASE_MINUTES = 5


def _utc(value: datetime) -> datetime:
    if value.tzinfo is None or value.utcoffset() is None:
        return value.replace(tzinfo=timezone.utc)
    return value.astimezone(timezone.utc)


def enqueue_due_campaigns(
    session_factory: Callable = SessionLocal,
    *,
    now: datetime | None = None,
    limit: int = 10,
) -> int:
    current = _utc(now or utc_now())
    enqueued = 0
    with session_factory() as db:
        campaigns = db.scalars(
            select(NewsletterCampaign)
            .where(
                NewsletterCampaign.status == "scheduled",
                NewsletterCampaign.next_run_at.is_not(None),
                NewsletterCampaign.next_run_at <= current,
            )
            .order_by(NewsletterCampaign.next_run_at.asc(), NewsletterCampaign.id.asc())
            .with_for_update(skip_locked=True)
            .limit(max(1, min(limit, 50)))
        ).all()
        for campaign in campaigns:
            run_at = _utc(campaign.next_run_at or current)
            period_key = "once" if campaign.cadence == "once" else run_at.date().isoformat()
            subscriptions = db.scalars(
                select(NewsletterSubscription)
                .where(NewsletterSubscription.status == "active")
                .order_by(NewsletterSubscription.id.asc())
            ).all()
            for subscription in subscriptions:
                exists = db.scalar(
                    select(NewsletterCampaignDelivery.id).where(
                        NewsletterCampaignDelivery.campaign_id == campaign.id,
                        NewsletterCampaignDelivery.subscription_id == subscription.id,
                        NewsletterCampaignDelivery.period_key == period_key,
                    )
                )
                if exists is None:
                    db.add(
                        NewsletterCampaignDelivery(
                            campaign_id=campaign.id,
                            subscription_id=subscription.id,
                            period_key=period_key,
                            status="pending",
                            attempt_count=0,
                            next_attempt_at=current,
                            lease_until=None,
                            sent_at=None,
                            last_error_code=None,
                            created_at=current,
                            updated_at=current,
                        )
                    )
            campaign.last_enqueued_at = current
            campaign.updated_at = current
            if campaign.cadence == "daily":
                campaign.next_run_at = max(run_at, current) + timedelta(days=1)
            else:
                campaign.status = "sending" if subscriptions else "sent"
                campaign.next_run_at = None
                if not subscriptions:
                    campaign.last_sent_at = current
            enqueued += 1
        db.commit()
    return enqueued


def _story_rows(db: Session, campaign: NewsletterCampaign, period_key: str, now: datetime):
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
            NewsArticle.status.in_(PUBLIC_STATES),
            NewsArticle.published_version_number.is_not(None),
            NewsArticle.published_at.is_not(None),
        )
    )
    if campaign.campaign_type == "selected_stories":
        slugs = campaign.article_slugs or []
        if not slugs:
            return []
        rows = db.execute(statement.where(NewsArticle.slug.in_(slugs))).all()
        by_slug = {article.slug: (article, version) for article, version in rows}
        return [by_slug[slug] for slug in slugs if slug in by_slug]
    if campaign.campaign_type == "daily_digest":
        # The digest covers the rolling 24-hour window ending at this worker run.
        since = now - timedelta(days=1)
        return db.execute(
            statement.where(
                NewsArticle.published_at >= since,
                NewsArticle.published_at <= now,
            )
            .order_by(desc(NewsArticle.published_at))
            .limit(10)
        ).all()
    return []


def _campaign_body(db: Session, campaign: NewsletterCampaign, period_key: str, now: datetime, token: str) -> str:
    lines = [campaign.introduction.strip(), ""]
    story_rows = _story_rows(db, campaign, period_key, now)
    if story_rows:
        lines.append("Selected stories")
        lines.append("---------------")
        for article, version in story_rows:
            story_url = settings.public_app_url.rstrip("/") + "/news/" + quote(article.slug, safe="")
            lines.extend(
                [
                    version.title,
                    version.summary,
                    story_url,
                    "",
                ]
            )
    unsubscribe_url = (
        settings.public_app_url.rstrip("/")
        + "/newsletter/unsubscribe?token="
        + quote(token, safe="")
    )
    lines.extend(
        [
            "You are receiving this message because you confirmed a newsletter subscription.",
            "Unsubscribe: " + unsubscribe_url,
        ]
    )
    return "\n".join(lines)


def _finalize_one_time_campaign_if_idle(db: Session, campaign: NewsletterCampaign) -> None:
    if campaign.cadence != "once":
        return

    # Serialize campaign finalization across worker replicas. Without the parent
    # row lock, two workers completing the final deliveries at the same time
    # could both observe the other's uncommitted "sending" row and leave the
    # campaign permanently stuck in the sending state.
    db.flush()
    locked_campaign = db.scalar(
        select(NewsletterCampaign)
        .where(NewsletterCampaign.id == campaign.id)
        .with_for_update()
        .execution_options(populate_existing=True)
    )
    if locked_campaign is None or locked_campaign.cadence != "once" or locked_campaign.status != "sending":
        return
    campaign = locked_campaign

    outstanding = int(db.scalar(
        select(func.count(NewsletterCampaignDelivery.id)).where(
            NewsletterCampaignDelivery.campaign_id == campaign.id,
            or_(
                NewsletterCampaignDelivery.status.in_(("pending", "sending")),
                and_(
                    NewsletterCampaignDelivery.status == "failed",
                    NewsletterCampaignDelivery.next_attempt_at.is_not(None),
                ),
            ),
        )
    ) or 0)
    if outstanding:
        return

    unknown = int(db.scalar(
        select(func.count(NewsletterCampaignDelivery.id)).where(
            NewsletterCampaignDelivery.campaign_id == campaign.id,
            NewsletterCampaignDelivery.status == "delivery_unknown",
        )
    ) or 0)
    failed = int(db.scalar(
        select(func.count(NewsletterCampaignDelivery.id)).where(
            NewsletterCampaignDelivery.campaign_id == campaign.id,
            NewsletterCampaignDelivery.status == "failed",
        )
    ) or 0)
    campaign.status = "needs_review" if unknown else ("failed" if failed else "sent")
    # last_sent_at is set only by a confirmed send (or manager's mark-sent decision).
    campaign.updated_at = utc_now()


def deliver_one_due(
    session_factory: Callable = SessionLocal,
    *,
    now: datetime | None = None,
) -> bool:
    current = _utc(now or utc_now())
    due_pending = and_(
        NewsletterCampaignDelivery.status == "pending",
        or_(NewsletterCampaignDelivery.next_attempt_at.is_(None), NewsletterCampaignDelivery.next_attempt_at <= current),
    )
    due_retry = and_(
        NewsletterCampaignDelivery.status == "failed",
        NewsletterCampaignDelivery.next_attempt_at.is_not(None),
        NewsletterCampaignDelivery.next_attempt_at <= current,
    )
    expired_lease = and_(
        NewsletterCampaignDelivery.status == "sending",
        NewsletterCampaignDelivery.lease_until.is_not(None),
        NewsletterCampaignDelivery.lease_until <= current,
    )
    with session_factory() as db:
        # A worker may have died before or after the remote SMTP server accepted
        # the message. An expired sending lease is therefore not safe to retry.
        expired = db.scalar(
            select(NewsletterCampaignDelivery)
            .join(NewsletterCampaign, NewsletterCampaign.id == NewsletterCampaignDelivery.campaign_id)
            .where(
                expired_lease,
                NewsletterCampaign.status.in_(("scheduled", "sending")),
            )
            .order_by(NewsletterCampaignDelivery.created_at.asc(), NewsletterCampaignDelivery.id.asc())
            .with_for_update(skip_locked=True)
            .limit(1)
        )
        if expired is not None:
            expired.status = "delivery_unknown"
            expired.lease_until = None
            expired.next_attempt_at = None
            expired.last_error_code = "worker_lease_expired_after_claim"
            expired.updated_at = current
            campaign = db.get(NewsletterCampaign, expired.campaign_id)
            if campaign is not None:
                _finalize_one_time_campaign_if_idle(db, campaign)
            db.commit()
            logger.warning("newsletter delivery %s moved to manual review after lease expiry", expired.id)
            return True

        delivery = db.scalar(
            select(NewsletterCampaignDelivery)
            .join(NewsletterCampaign, NewsletterCampaign.id == NewsletterCampaignDelivery.campaign_id)
            .join(NewsletterSubscription, NewsletterSubscription.id == NewsletterCampaignDelivery.subscription_id)
            .where(
                or_(due_pending, due_retry),
                NewsletterCampaign.status.in_(("scheduled", "sending")),
                NewsletterSubscription.status == "active",
            )
            .order_by(NewsletterCampaignDelivery.created_at.asc(), NewsletterCampaignDelivery.id.asc())
            .with_for_update(skip_locked=True)
            .limit(1)
        )
        if delivery is None:
            return False
        delivery.status = "sending"
        delivery.attempt_count += 1
        delivery.lease_until = current + timedelta(minutes=LEASE_MINUTES)
        delivery.next_attempt_at = None
        delivery.updated_at = current
        delivery_id = delivery.id
        db.commit()

    success = False
    error_code = None
    delivery_outcome = "not_sent"
    with session_factory() as db:
        delivery = db.get(NewsletterCampaignDelivery, delivery_id)
        if delivery is None:
            return True
        campaign = db.get(NewsletterCampaign, delivery.campaign_id)
        subscription = db.get(NewsletterSubscription, delivery.subscription_id)
        if campaign is None or subscription is None or subscription.status != "active":
            error_code = "subscription_not_active"
            delivery_outcome = "terminal"
        else:
            try:
                if subscription.unsubscribe_token_ciphertext:
                    token = _newsletter_cipher().decrypt(
                        subscription.unsubscribe_token_ciphertext.encode("ascii")
                    ).decode("utf-8")
                else:
                    token = secrets.token_urlsafe(32)
                    subscription.unsubscribe_token_digest = _token_digest(token)
                    subscription.unsubscribe_token_ciphertext = _newsletter_cipher().encrypt(
                        token.encode("utf-8")
                    ).decode("ascii")
                    subscription.updated_at = current
                    db.commit()
                recipient = _decrypt_email(subscription.email_ciphertext)
                body = _campaign_body(db, campaign, delivery.period_key, current, token)
                send_email(recipient, campaign.subject, body)
                success = True
            except EmailDeliveryError as exc:
                # Never store the raw error/message; retain only a bounded type code.
                error_code = type(exc).__name__[:80]
                delivery_outcome = exc.outcome
            except Exception as exc:
                # Unexpected errors before the SMTP sender reports submission are safe
                # to retry; raw exception text can include recipient/SMTP details.
                error_code = type(exc).__name__[:80]
                delivery_outcome = "not_sent"

        delivery = db.get(NewsletterCampaignDelivery, delivery_id)
        if delivery is None:
            return True
        delivery.lease_until = None
        delivery.updated_at = utc_now()
        if success:
            delivery.status = "sent"
            delivery.sent_at = utc_now()
            delivery.last_error_code = None
            if campaign is not None:
                campaign.last_sent_at = utc_now()
                campaign.updated_at = utc_now()
        elif delivery_outcome == "unknown":
            delivery.status = "delivery_unknown"
            delivery.last_error_code = error_code or "smtp_delivery_outcome_unknown"
            delivery.next_attempt_at = None
        elif delivery_outcome == "terminal":
            delivery.status = "failed"
            delivery.last_error_code = error_code or "delivery_terminal_failure"
            delivery.next_attempt_at = None
        else:
            delivery.status = "failed"
            delivery.last_error_code = error_code or "delivery_failed"
            delivery.next_attempt_at = (
                utc_now() + timedelta(seconds=min(60 * (2 ** max(0, delivery.attempt_count - 1)), 3600))
                if delivery.attempt_count < MAX_ATTEMPTS else None
            )
        if campaign is not None:
            _finalize_one_time_campaign_if_idle(db, campaign)
        db.commit()
    if not success:
        logger.warning("newsletter delivery %s failed with %s", delivery_id, error_code)
    return True


def run_once(session_factory: Callable = SessionLocal, *, now: datetime | None = None, batch_size: int = 25) -> int:
    current = _utc(now or utc_now())
    enqueue_due_campaigns(session_factory, now=current)
    processed = 0
    for _ in range(max(1, min(batch_size, 200))):
        if not deliver_one_due(session_factory, now=current):
            break
        processed += 1
    return processed


def main() -> None:
    logging.basicConfig(level=logging.INFO)
    logger.info("newsletter worker started")
    while True:
        try:
            run_once()
        except Exception:
            logger.exception("newsletter worker iteration failed")
        time.sleep(settings.newsletter_worker_poll_seconds)


if __name__ == "__main__":
    main()
