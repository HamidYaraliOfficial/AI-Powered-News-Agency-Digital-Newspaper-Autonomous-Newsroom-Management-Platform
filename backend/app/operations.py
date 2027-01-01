from fastapi import APIRouter, Depends
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.database import get_db
from app.dependencies import require_roles
from app.models import NotificationDigestDelivery, User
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

