from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy import desc, func, select, update
from sqlalchemy.orm import Session

from app.database import get_db
from app.dependencies import get_current_user
from app.models import NotificationPreference, User, UserNotification, utc_now
from app.schemas import (
    UserNotificationActionResponse,
    UserNotificationListResponse,
    UserNotificationResponse,
    NotificationPreferencesResponse,
    NotificationPreferencesUpdateRequest,
)


router = APIRouter(prefix="/api/notifications", tags=["notifications"])


def _notification_response(db: Session, item: UserNotification) -> UserNotificationResponse:
    actor = db.get(User, item.actor_user_id) if item.actor_user_id else None
    return UserNotificationResponse(
        id=item.id,
        actor_user_id=item.actor_user_id,
        actor_email=actor.email if actor else None,
        notification_type=item.notification_type,
        title=item.title,
        message=item.message,
        resource_type=item.resource_type,
        resource_id=item.resource_id,
        action_url=item.action_url,
        is_read=item.read_at is not None,
        read_at=item.read_at,
        created_at=item.created_at,
    )


@router.get("", response_model=UserNotificationListResponse)
def list_my_notifications(
    unread_only: bool = False,
    limit: int = Query(default=50, ge=1, le=100),
    offset: int = Query(default=0, ge=0),
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
) -> UserNotificationListResponse:
    base = select(UserNotification).where(UserNotification.recipient_user_id == user.id)
    unread_count = int(
        db.scalar(
            select(func.count(UserNotification.id)).where(
                UserNotification.recipient_user_id == user.id,
                UserNotification.read_at.is_(None),
            )
        ) or 0
    )
    if unread_only:
        base = base.where(UserNotification.read_at.is_(None))
    rows = db.scalars(
        base.order_by(desc(UserNotification.created_at), desc(UserNotification.id))
        .offset(offset)
        .limit(limit)
    ).all()
    return UserNotificationListResponse(
        items=[_notification_response(db, item) for item in rows],
        unread_count=unread_count,
        limit=limit,
        offset=offset,
    )


@router.patch("/{notification_id}/read", response_model=UserNotificationActionResponse)
def mark_notification_read(
    notification_id: str,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
) -> UserNotificationActionResponse:
    item = db.scalar(
        select(UserNotification)
        .where(
            UserNotification.id == notification_id,
            UserNotification.recipient_user_id == user.id,
        )
        .with_for_update()
    )
    if item is None:
        raise HTTPException(status_code=404, detail="Notification not found")
    if item.read_at is None:
        item.read_at = utc_now()
        db.commit()
        return UserNotificationActionResponse(updated_count=1, message="Notification marked as read.")
    return UserNotificationActionResponse(updated_count=0, message="Notification was already read.")


@router.post("/read-all", response_model=UserNotificationActionResponse)
def mark_all_notifications_read(
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
) -> UserNotificationActionResponse:
    result = db.execute(
        update(UserNotification)
        .where(
            UserNotification.recipient_user_id == user.id,
            UserNotification.read_at.is_(None),
        )
        .values(read_at=utc_now())
    )
    db.commit()
    count = int(result.rowcount or 0)
    return UserNotificationActionResponse(
        updated_count=count,
        message="Unread notifications marked as read.",
    )



@router.get("/preferences", response_model=NotificationPreferencesResponse)
def get_notification_preferences(
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
) -> NotificationPreferencesResponse:
    preferences = db.get(NotificationPreference, user.id)
    if preferences is None:
        preferences = NotificationPreference(user_id=user.id)
        db.add(preferences)
        db.commit()
        db.refresh(preferences)
    return NotificationPreferencesResponse(
        assignment_notifications=preferences.assignment_notifications,
        feedback_notifications=preferences.feedback_notifications,
        message_notifications=preferences.message_notifications,
        breaking_news_notifications=preferences.breaking_news_notifications,
        comment_notifications=preferences.comment_notifications,
        daily_digest_notifications=preferences.daily_digest_notifications,
        updated_at=preferences.updated_at,
    )


@router.put("/preferences", response_model=NotificationPreferencesResponse)
def update_notification_preferences(
    payload: NotificationPreferencesUpdateRequest,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
) -> NotificationPreferencesResponse:
    changes = payload.model_dump(exclude_unset=True)
    if not changes:
        raise HTTPException(status_code=422, detail="At least one notification preference must be provided")
    if any(value is None for value in changes.values()):
        raise HTTPException(status_code=422, detail="Notification preferences cannot be null")
    preferences = db.get(NotificationPreference, user.id)
    if preferences is None:
        preferences = NotificationPreference(user_id=user.id)
        db.add(preferences)
    for field, value in changes.items():
        setattr(preferences, field, value)
    preferences.updated_at = utc_now()
    db.commit()
    db.refresh(preferences)
    return NotificationPreferencesResponse(
        assignment_notifications=preferences.assignment_notifications,
        feedback_notifications=preferences.feedback_notifications,
        message_notifications=preferences.message_notifications,
        breaking_news_notifications=preferences.breaking_news_notifications,
        comment_notifications=preferences.comment_notifications,
        daily_digest_notifications=preferences.daily_digest_notifications,
        updated_at=preferences.updated_at,
    )
