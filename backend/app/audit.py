from collections import defaultdict
from datetime import timedelta

from fastapi import APIRouter, Depends, Query
from sqlalchemy import desc, func, select
from sqlalchemy.orm import Session

from app.database import get_db
from app.dependencies import require_roles
from app.models import AuditEvent, User, utc_now
from app.schemas import (
    AuditEventResponse,
    AuthAbuseFingerprintMetric,
    AuthLockedAccountItem,
    AuthSecurityDashboardResponse,
)


router = APIRouter(prefix="/api/audit", tags=["audit"])


@router.get("/events", response_model=list[AuditEventResponse])
def list_audit_events(
    action: str | None = None,
    resource_type: str | None = None,
    resource_id: str | None = None,
    limit: int = Query(default=100, ge=1, le=500),
    db: Session = Depends(get_db),
    user: User = Depends(require_roles("super_admin")),
) -> list[AuditEventResponse]:
    statement = select(AuditEvent).order_by(desc(AuditEvent.created_at)).limit(limit)
    if action:
        statement = statement.where(AuditEvent.action == action)
    if resource_type:
        statement = statement.where(AuditEvent.resource_type == resource_type)
    if resource_id:
        statement = statement.where(AuditEvent.resource_id == resource_id)

    events = db.scalars(statement).all()
    return [
        AuditEventResponse(
            id=event.id,
            actor_user_id=event.actor_user_id,
            actor_type=event.actor_type,
            action=event.action,
            resource_type=event.resource_type,
            resource_id=event.resource_id,
            outcome=event.outcome,
            metadata_json=event.metadata_json,
            request_id=event.request_id,
            created_at=event.created_at,
        )
        for event in events
    ]


def _masked_email(email: str) -> str:
    local, separator, domain = email.partition("@")
    if not separator:
        return "***"
    visible = local[:1] if local else ""
    return f"{visible}{'•' * max(3, min(len(local) - 1, 8))}@{domain}"


@router.get("/auth-security", response_model=AuthSecurityDashboardResponse)
def get_auth_security_dashboard(
    period_hours: int = Query(default=24, ge=1, le=168),
    db: Session = Depends(get_db),
    user: User = Depends(require_roles("super_admin")),
) -> AuthSecurityDashboardResponse:
    """Return bounded, PII-minimized authentication abuse signals for super admins."""
    now = utc_now()
    period_start = now - timedelta(hours=period_hours)
    tracked_actions = (
        "auth.login_failed",
        "auth.login_locked",
        "auth.login_blocked_lockout",
    )
    base_filter = (
        AuditEvent.created_at >= period_start,
        AuditEvent.action.in_(tracked_actions),
    )
    total_event_count = int(
        db.scalar(select(func.count(AuditEvent.id)).where(*base_filter)) or 0
    )
    event_limit = 5000
    events = db.scalars(
        select(AuditEvent)
        .where(*base_filter)
        .order_by(desc(AuditEvent.created_at), desc(AuditEvent.id))
        .limit(event_limit)
    ).all()

    failed_logins = 0
    lockout_events = 0
    blocked_attempts = 0
    accounts: dict[str, dict[str, int]] = defaultdict(
        lambda: {"event_count": 0, "failed_attempts": 0, "lockout_events": 0, "blocked_attempts": 0}
    )
    clients: dict[str, dict[str, int]] = defaultdict(
        lambda: {"event_count": 0, "failed_attempts": 0, "lockout_events": 0, "blocked_attempts": 0}
    )

    for event in events:
        metadata = event.metadata_json or {}
        if event.action in {"auth.login_failed", "auth.login_locked"}:
            failed_logins += 1
        if event.action == "auth.login_locked":
            lockout_events += 1
        elif event.action == "auth.login_blocked_lockout":
            blocked_attempts += 1

        event_kinds = {
            "auth.login_failed": ("failed_attempts",),
            "auth.login_locked": ("failed_attempts", "lockout_events"),
            "auth.login_blocked_lockout": ("blocked_attempts",),
        }.get(event.action, ())
        account_fingerprint = metadata.get("account_fingerprint")
        client_fingerprint = metadata.get("client_fingerprint")
        for fingerprint, collection in (
            (account_fingerprint, accounts),
            (client_fingerprint, clients),
        ):
            if not isinstance(fingerprint, str) or len(fingerprint) != 64:
                continue
            metric = collection[fingerprint]
            metric["event_count"] += 1
            for event_kind in event_kinds:
                metric[event_kind] += 1

    def top_fingerprints(values: dict[str, dict[str, int]]) -> list[AuthAbuseFingerprintMetric]:
        ranked = sorted(
            values.items(),
            key=lambda item: (
                item[1]["event_count"],
                item[1]["blocked_attempts"],
                item[1]["failed_attempts"],
                item[0],
            ),
            reverse=True,
        )[:10]
        return [
            AuthAbuseFingerprintMetric(
                fingerprint_prefix=fingerprint[:16],
                event_count=metrics["event_count"],
                failed_attempts=metrics["failed_attempts"],
                lockout_events=metrics["lockout_events"],
                blocked_attempts=metrics["blocked_attempts"],
            )
            for fingerprint, metrics in ranked
        ]

    active_lock_filter = (
        User.is_active.is_(True),
        User.login_locked_until.is_not(None),
        User.login_locked_until > now,
    )
    active_locked_accounts = int(
        db.scalar(select(func.count(User.id)).where(*active_lock_filter)) or 0
    )
    locked_users = db.scalars(
        select(User)
        .where(*active_lock_filter)
        .order_by(User.login_locked_until.asc(), User.id.asc())
        .limit(100)
    ).all()

    return AuthSecurityDashboardResponse(
        generated_at=now,
        period_start=period_start,
        period_hours=period_hours,
        failed_logins=failed_logins,
        lockout_events=lockout_events,
        blocked_attempts=blocked_attempts,
        active_locked_accounts=active_locked_accounts,
        locked_accounts=[
            AuthLockedAccountItem(
                user_id=locked_user.id,
                masked_email=_masked_email(locked_user.email),
                failed_attempts=locked_user.login_failed_attempts,
                locked_until=locked_user.login_locked_until,
                last_failed_at=locked_user.login_last_failed_at,
            )
            for locked_user in locked_users
        ],
        top_account_fingerprints=top_fingerprints(accounts),
        top_client_fingerprints=top_fingerprints(clients),
        sampled_event_count=len(events),
        event_sample_truncated=total_event_count > len(events),
    )

