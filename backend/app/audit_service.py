from sqlalchemy.orm import Session

from app.models import AuditEvent


def add_audit_event(
    db: Session,
    *,
    action: str,
    resource_type: str,
    resource_id: str | None = None,
    actor_user_id: str | None = None,
    actor_type: str | None = None,
    outcome: str = "success",
    metadata: dict | None = None,
    request_id: str | None = None,
) -> AuditEvent:
    resolved_actor_type = actor_type or ("user" if actor_user_id else "anonymous")
    event = AuditEvent(
        actor_user_id=actor_user_id,
        actor_type=resolved_actor_type,
        action=action,
        resource_type=resource_type,
        resource_id=resource_id,
        outcome=outcome,
        metadata_json=metadata or {},
        request_id=request_id,
    )
    db.add(event)
    return event
