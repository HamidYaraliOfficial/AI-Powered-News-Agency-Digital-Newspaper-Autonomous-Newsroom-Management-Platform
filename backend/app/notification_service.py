from app.models import UserNotification


def add_user_notification(
    db,
    *,
    recipient_user_id: str,
    actor_user_id: str | None,
    notification_type: str,
    title: str,
    message: str,
    resource_type: str,
    resource_id: str,
    action_url: str,
) -> None:
    if actor_user_id is not None and actor_user_id == recipient_user_id:
        return
    db.add(
        UserNotification(
            recipient_user_id=recipient_user_id,
            actor_user_id=actor_user_id,
            notification_type=notification_type,
            title=title[:200],
            message=message,
            resource_type=resource_type,
            resource_id=resource_id,
            action_url=action_url[:500],
        )
    )
