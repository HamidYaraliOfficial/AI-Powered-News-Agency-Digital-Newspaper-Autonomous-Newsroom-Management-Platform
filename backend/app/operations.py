from fastapi import APIRouter, Depends, HTTPException, Request, status
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.audit_service import add_audit_event
from app.database import get_db
from app.dependencies import require_roles
from app.models import NotificationDigestDelivery, User, utc_now
from app.schemas import NotificationDigestManualReviewRequest
from app.worker_status import get_worker_heartbeats


router = APIRouter(prefix="/api/admin/operations", tags=["operations"])


@router.get("/workers")
def read_worker_status(
    db: Session = Depends(get_db),
    user: User = Depends(require_roles("super_admin")),
) -> dict:
    # The DB dependency makes the operational endpoint share the API request
    # lifecycle; the heartbeat itself is stored in Redis with a short TTL.
    return get_worker_heartbeats()

@router.get("/notification-digests")
def read_notification_digest_status(
    db: Session = Depends(get_db),
    user: User = Depends(require_roles("super_admin")),
) -> dict:
    """Return privacy-minimized digest delivery health for operations staff."""
    known_statuses = (
        "pending",
        "sending",
        "sent",
        "failed",
        "delivery_unknown",
        "cancelled",
    )
    grouped = db.execute(
        select(
            NotificationDigestDelivery.status,
            func.count(NotificationDigestDelivery.id),
        ).group_by(NotificationDigestDelivery.status)
    ).all()
    counts = {status: 0 for status in known_statuses}
    for status, count in grouped:
        if status in counts:
            counts[status] = int(count)

    unknown_rows = db.scalars(
        select(NotificationDigestDelivery)
        .where(NotificationDigestDelivery.status == "delivery_unknown")
        .order_by(
            NotificationDigestDelivery.created_at.desc(),
            NotificationDigestDelivery.id.desc(),
        )
        .limit(20)
    ).all()
    return {
        "status_counts": counts,
        "delivery_unknown": [
            {
                "id": item.id,
                "period_key": item.period_key,
                "notification_count": item.notification_count,
                "attempt_count": item.attempt_count,
                "created_at": item.created_at,
                "last_error_code": item.last_error_code,
            }
            for item in unknown_rows
        ],
    }

@router.patch("/notification-digests/{delivery_id}/review")
def review_notification_digest_delivery(
    delivery_id: str,
    payload: NotificationDigestManualReviewRequest,
    request: Request,
    db: Session = Depends(get_db),
    user: User = Depends(require_roles("super_admin")),
) -> dict:
    """Resolve an ambiguous SMTP result only after external provider review."""
    delivery = db.scalar(
        select(NotificationDigestDelivery)
        .where(NotificationDigestDelivery.id == delivery_id)
        .with_for_update()
    )
    if delivery is None:
        raise HTTPException(status_code=404, detail="Digest delivery not found")
    if delivery.status != "delivery_unknown" or delivery.manual_resolution is not None:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Only an unresolved delivery-unknown digest can be reviewed once.",
        )

    now = utc_now()
    reason = payload.reason.strip()
    if len(reason) < 20:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="A non-whitespace review reason of at least 20 characters is required.",
        )
    if payload.resolution == "confirmed_not_sent":
        if delivery.attempt_count >= 5:
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail="The bounded automatic retry budget is exhausted; use the documented incident process.",
            )
        delivery.status = "failed"
        delivery.next_attempt_at = now
        delivery.sent_at = None
        delivery.last_error_code = "manual_review_confirmed_not_sent"
    else:
        delivery.status = "sent"
        delivery.next_attempt_at = None
        delivery.sent_at = now
        delivery.last_error_code = None

    delivery.lease_until = None
    delivery.manual_resolution = payload.resolution
    delivery.reviewed_by_user_id = user.id
    delivery.reviewed_at = now
    delivery.review_note = reason
    delivery.updated_at = now

    add_audit_event(
        db,
        action="notification_digest.delivery_unknown_reviewed",
        resource_type="notification_digest_delivery",
        resource_id=delivery.id,
        actor_user_id=user.id,
        metadata={
            "resolution": payload.resolution,
            "period_key": delivery.period_key,
            "attempt_count": delivery.attempt_count,
            "reason_length": len(reason),
        },
        request_id=getattr(request.state, "request_id", None),
    )
    db.commit()
    db.refresh(delivery)
    return {
        "id": delivery.id,
        "period_key": delivery.period_key,
        "status": delivery.status,
        "manual_resolution": delivery.manual_resolution,
        "reviewed_at": delivery.reviewed_at,
        "next_attempt_at": delivery.next_attempt_at,
        "sent_at": delivery.sent_at,
    }

