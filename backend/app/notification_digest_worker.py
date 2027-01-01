"""Opt-in daily email digest for unread in-app notifications.

The digest is generated for the previous UTC calendar day. A per-user/day
ledger, row locks and delivery leases prevent duplicate sends across replicas.
Ambiguous SMTP outcomes and expired sending leases are quarantined for review;
they are never blindly retried.
"""

import logging
import time
from datetime import datetime, time as datetime_time, timedelta, timezone
from typing import Callable

from sqlalchemy import and_, delete, or_, select, func
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.config import settings
from app.database import SessionLocal
from app.email_service import EmailDeliveryError, send_email
from app.models import (
    NotificationDigestDelivery,
    NotificationPreference,
    User,
    UserNotification,
    utc_now,
)
from app.worker_status import set_worker_heartbeat


logger = logging.getLogger("newsroom.notification_digest_worker")
MAX_ATTEMPTS = 5
LEASE_MINUTES = 5
MAX_ITEMS_PER_EMAIL = 50
MAX_MESSAGE_LENGTH = 500


def _utc(value: datetime) -> datetime:
    if value.tzinfo is None or value.utcoffset() is None:
        return value.replace(tzinfo=timezone.utc)
    return value.astimezone(timezone.utc)


def _period_bounds(period_key: str) -> tuple[datetime, datetime]:
    day = datetime.strptime(period_key, "%Y-%m-%d").date()
    start = datetime.combine(day, datetime_time.min, tzinfo=timezone.utc)
    return start, start + timedelta(days=1)


def enqueue_daily_digests(
    session_factory: Callable = SessionLocal,
    *,
    now: datetime | None = None,
    force: bool = False,
    limit: int = 500,
) -> int:
    """Create one digest ledger row per opted-in user for the prior UTC day.

    The scheduler may poll continuously after the configured UTC hour. The
    unique (user_id, period_key) constraint makes repeated enqueue passes safe.
    """
    current = _utc(now or utc_now())
    if not force and current.hour < settings.notification_digest_hour_utc:
        return 0

    period_day = current.date() - timedelta(days=1)
    period_key = period_day.isoformat()
    start, end = _period_bounds(period_key)
    created = 0

    with session_factory() as db:
        eligible_users = db.scalars(
            select(User)
            .join(NotificationPreference, NotificationPreference.user_id == User.id)
            .where(
                User.is_active.is_(True),
                User.email_verified.is_(True),
                NotificationPreference.daily_digest_notifications.is_(True),
            )
            .order_by(User.id.asc())
            .with_for_update(skip_locked=True)
            .limit(max(1, min(limit, 2000)))
        ).all()

        for recipient in eligible_users:
            unread_count = int(
                db.scalar(
                    select(func.count(UserNotification.id)).where(
                        UserNotification.recipient_user_id == recipient.id,
                        UserNotification.read_at.is_(None),
                        UserNotification.created_at >= start,
                        UserNotification.created_at < end,
                    )
                ) or 0
            )
            if unread_count == 0:
                continue

            existing = db.scalar(
                select(NotificationDigestDelivery.id).where(
                    NotificationDigestDelivery.user_id == recipient.id,
                    NotificationDigestDelivery.period_key == period_key,
                )
            )
            if existing is not None:
                continue

            delivery = NotificationDigestDelivery(
                user_id=recipient.id,
                period_key=period_key,
                notification_count=unread_count,
                status="pending",
                attempt_count=0,
                next_attempt_at=current,
                lease_until=None,
                sent_at=None,
                last_error_code=None,
                created_at=current,
                updated_at=current,
            )
            # Preserve the enclosing transaction if another replica inserted
            # this user's period between the existence check and flush.
            try:
                with db.begin_nested():
                    db.add(delivery)
                    db.flush()
            except IntegrityError:
                continue
            created += 1

        db.commit()
    return created


def _digest_body(
    *,
    recipient_email: str,
    period_key: str,
    total_unread_count: int,
    notifications: list[UserNotification],
) -> str:
    lines = [
        "Your daily newsroom notification digest",
        "Date (UTC): " + period_key,
        "Unread notifications: " + str(total_unread_count),
        (
            "Showing the " + str(len(notifications)) + " most recent items."
            if total_unread_count > len(notifications)
            else ""
        ),
        "",
    ]
    for index, item in enumerate(notifications, start=1):
        lines.extend(
            [
                f"{index}. {item.title}",
                item.message[:MAX_MESSAGE_LENGTH],
                "Received (UTC): " + _utc(item.created_at).isoformat(),
                "Open: " + settings.public_app_url.rstrip("/") + (
                    item.action_url
                    if item.action_url.startswith("/") and not item.action_url.startswith("//")
                    else "/account/notifications"
                ),
                "",
            ]
        )
    lines.extend(
        [
            "This digest was sent because daily email digests are enabled in your account.",
            "You can disable this email in Account → Notification preferences.",
            "Recipient: " + recipient_email,
        ]
    )
    return "\n".join(lines)


def _expire_one_lease(db: Session, current: datetime) -> bool:
    expired = db.scalar(
        select(NotificationDigestDelivery)
        .where(
            NotificationDigestDelivery.status == "sending",
            NotificationDigestDelivery.lease_until.is_not(None),
            NotificationDigestDelivery.lease_until <= current,
        )
        .order_by(
            NotificationDigestDelivery.lease_until.asc(),
            NotificationDigestDelivery.id.asc(),
        )
        .with_for_update(skip_locked=True)
        .limit(1)
    )
    if expired is None:
        return False

    expired.status = "delivery_unknown"
    expired.lease_until = None
    expired.next_attempt_at = None
    expired.last_error_code = "worker_lease_expired_after_claim"
    expired.updated_at = current
    db.commit()
    logger.warning(
        "notification digest %s moved to manual review after lease expiry",
        expired.id,
    )
    return True


def deliver_one_due(
    session_factory: Callable = SessionLocal,
    *,
    now: datetime | None = None,
) -> bool:
    current = _utc(now or utc_now())
    due_pending = and_(
        NotificationDigestDelivery.status == "pending",
        or_(
            NotificationDigestDelivery.next_attempt_at.is_(None),
            NotificationDigestDelivery.next_attempt_at <= current,
        ),
    )
    due_retry = and_(
        NotificationDigestDelivery.status == "failed",
        NotificationDigestDelivery.next_attempt_at.is_not(None),
        NotificationDigestDelivery.next_attempt_at <= current,
    )

    with session_factory() as db:
        if _expire_one_lease(db, current):
            return True

        # Cancel work that is no longer eligible before attempting a claim.
        # This covers users who opt out or become inactive after enqueue.
        ineligible = db.scalar(
            select(NotificationDigestDelivery)
            .outerjoin(User, User.id == NotificationDigestDelivery.user_id)
            .outerjoin(
                NotificationPreference,
                NotificationPreference.user_id == NotificationDigestDelivery.user_id,
            )
            .where(
                or_(due_pending, due_retry),
                or_(
                    User.id.is_(None),
                    User.is_active.is_(False),
                    User.email_verified.is_(False),
                    NotificationPreference.user_id.is_(None),
                    NotificationPreference.daily_digest_notifications.is_(False),
                ),
            )
            .order_by(
                NotificationDigestDelivery.created_at.asc(),
                NotificationDigestDelivery.id.asc(),
            )
            .with_for_update(skip_locked=True)
            .limit(1)
        )
        if ineligible is not None:
            ineligible.status = "cancelled"
            ineligible.lease_until = None
            ineligible.next_attempt_at = None
            ineligible.last_error_code = "recipient_opted_out_or_ineligible"
            ineligible.updated_at = current
            db.commit()
            return True

        delivery = db.scalar(
            select(NotificationDigestDelivery)
            .join(User, User.id == NotificationDigestDelivery.user_id)
            .join(
                NotificationPreference,
                NotificationPreference.user_id == NotificationDigestDelivery.user_id,
            )
            .where(
                or_(due_pending, due_retry),
                User.is_active.is_(True),
                User.email_verified.is_(True),
                NotificationPreference.daily_digest_notifications.is_(True),
            )
            .order_by(
                NotificationDigestDelivery.created_at.asc(),
                NotificationDigestDelivery.id.asc(),
            )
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
    outcome = "not_sent"
    error_code: str | None = None

    with session_factory() as db:
        delivery = db.get(NotificationDigestDelivery, delivery_id)
        if delivery is None:
            return True
        recipient = db.get(User, delivery.user_id)
        preference = db.get(NotificationPreference, delivery.user_id)
        period_start, period_end = _period_bounds(delivery.period_key)

        if (
            recipient is None
            or not recipient.is_active
            or not recipient.email_verified
            or preference is None
            or not preference.daily_digest_notifications
        ):
            outcome = "cancelled"
            error_code = "recipient_opted_out_or_ineligible"
        else:
            notifications = db.scalars(
                select(UserNotification)
                .where(
                    UserNotification.recipient_user_id == recipient.id,
                    UserNotification.read_at.is_(None),
                    UserNotification.created_at >= period_start,
                    UserNotification.created_at < period_end,
                )
                .order_by(
                    UserNotification.created_at.asc(),
                    UserNotification.id.asc(),
                )
                .limit(MAX_ITEMS_PER_EMAIL)
            ).all()

            if not notifications:
                delivery.status = "cancelled"
                delivery.lease_until = None
                delivery.next_attempt_at = None
                delivery.notification_count = 0
                delivery.last_error_code = None
                delivery.updated_at = current
                db.commit()
                return True

            try:
                body = _digest_body(
                    recipient_email=recipient.email,
                    period_key=delivery.period_key,
                    total_unread_count=delivery.notification_count,
                    notifications=notifications,
                )
                send_email(
                    recipient.email,
                    "Your daily newsroom notification digest",
                    body,
                )
                success = True
            except EmailDeliveryError as exc:
                outcome = exc.outcome
                error_code = type(exc).__name__[:80]
            except Exception as exc:
                outcome = "not_sent"
                error_code = type(exc).__name__[:80]

        delivery = db.get(NotificationDigestDelivery, delivery_id)
        if delivery is None:
            return True

        delivery.lease_until = None
        delivery.updated_at = current
        if success:
            delivery.status = "sent"
            delivery.sent_at = current
            delivery.last_error_code = None
            delivery.next_attempt_at = None
        elif outcome == "unknown":
            delivery.status = "delivery_unknown"
            delivery.last_error_code = error_code or "smtp_delivery_outcome_unknown"
            delivery.next_attempt_at = None
        elif outcome == "cancelled":
            delivery.status = "cancelled"
            delivery.last_error_code = error_code or "recipient_opted_out_or_ineligible"
            delivery.next_attempt_at = None
        elif outcome == "terminal":
            delivery.status = "failed"
            delivery.last_error_code = error_code or "delivery_terminal_failure"
            delivery.next_attempt_at = None
        else:
            delivery.status = "failed"
            delivery.last_error_code = error_code or "delivery_failed"
            delivery.next_attempt_at = (
                current
                + timedelta(
                    seconds=min(
                        60 * (2 ** max(0, delivery.attempt_count - 1)),
                        3600,
                    )
                )
                if delivery.attempt_count < MAX_ATTEMPTS
                else None
            )
        db.commit()

    if not success:
        logger.warning(
            "notification digest %s did not send; outcome=%s error=%s",
            delivery_id,
            outcome,
            error_code,
        )
    return True


def purge_expired_terminal_deliveries(
    session_factory: Callable = SessionLocal,
    *,
    now: datetime | None = None,
    retention_days: int | None = None,
    batch_size: int = 500,
) -> int:
    """Delete old terminal ledger rows but preserve ambiguous/in-flight work.

    Audit events are stored independently and are never deleted here.
    """
    current = _utc(now or utc_now())
    days = retention_days if retention_days is not None else settings.notification_digest_retention_days
    days = max(30, min(int(days), 3650))
    cutoff = current - timedelta(days=days)

    with session_factory() as db:
        expired_ids = db.scalars(
            select(NotificationDigestDelivery.id)
            .where(
                NotificationDigestDelivery.status.in_(("sent", "failed", "cancelled")),
                NotificationDigestDelivery.updated_at < cutoff,
                or_(
                    NotificationDigestDelivery.next_attempt_at.is_(None),
                    NotificationDigestDelivery.next_attempt_at <= current,
                ),
            )
            .order_by(
                NotificationDigestDelivery.updated_at.asc(),
                NotificationDigestDelivery.id.asc(),
            )
            .limit(max(1, min(int(batch_size), 2000)))
        ).all()
        if not expired_ids:
            return 0

        result = db.execute(
            delete(NotificationDigestDelivery).where(
                NotificationDigestDelivery.id.in_(expired_ids)
            )
        )
        deleted = int(result.rowcount or 0)
        db.commit()

    if deleted:
        logger.info("purged %s terminal notification digest ledger rows", deleted)
    return deleted


def run_once(
    session_factory: Callable = SessionLocal,
    *,
    now: datetime | None = None,
    batch_size: int = 50,
) -> int:
    current = _utc(now or utc_now())
    purge_expired_terminal_deliveries(session_factory, now=current)
    enqueue_daily_digests(session_factory, now=current)
    processed = 0
    for _ in range(max(1, min(batch_size, 200))):
        if not deliver_one_due(session_factory, now=current):
            break
        processed += 1
    return processed


def main() -> None:
    logging.basicConfig(level=logging.INFO)
    logger.info(
        "notification digest worker started; daily schedule=%02d:00 UTC",
        settings.notification_digest_hour_utc,
    )
    set_worker_heartbeat("notification-digest-worker", "starting")
    while True:
        try:
            processed = run_once()
            set_worker_heartbeat(
                "notification-digest-worker",
                "busy" if processed else "idle",
            )
        except Exception:
            logger.exception("notification digest worker iteration failed")
            set_worker_heartbeat("notification-digest-worker", "error")
        time.sleep(settings.notification_digest_worker_poll_seconds)


if __name__ == "__main__":
    main()
