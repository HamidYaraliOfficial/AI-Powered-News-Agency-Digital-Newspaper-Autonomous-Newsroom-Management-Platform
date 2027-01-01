from app.models import NotificationPreference, UserNotification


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
    preferences = db.get(NotificationPreference, recipient_user_id)
    preference_field = {
        "assignment_created": "assignment_notifications",
        "assignment_status_changed": "assignment_notifications",
        "assignment_cancelled": "assignment_notifications",
        "feedback_assigned": "feedback_notifications",
        "staff_message_received": "message_notifications",
        "staff_message_mention": "message_notifications",
        "breaking_news_created": "breaking_news_notifications",
        "breaking_news_updated": "breaking_news_notifications",
        "comment_moderation_update": "comment_notifications",
    }.get(notification_type)
    if preferences is not None and preference_field is not None and not getattr(preferences, preference_field):
        return
    db.add(
        UserNotification(
            recipient_user_id=recipient_user_id,
            actor_user_id=actor_user_id,
            notification_type=notification_type,
            title=title[:200],
            message=message[:1000],
            resource_type=resource_type,
            resource_id=resource_id,
            action_url=action_url[:500],
        )
    )
