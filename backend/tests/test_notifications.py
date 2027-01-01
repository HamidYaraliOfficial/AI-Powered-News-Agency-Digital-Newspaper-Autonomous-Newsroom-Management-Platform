from fastapi.testclient import TestClient
from sqlalchemy import create_engine, select
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app.database import get_db
from app.main import app
from app.models import Base, User, UserNotification
from app.notification_service import add_user_notification


def setup_client():
    engine = create_engine(
        "sqlite://",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    factory = sessionmaker(bind=engine, autoflush=False, autocommit=False)
    Base.metadata.create_all(bind=engine)

    def override_get_db():
        db = factory()
        try:
            yield db
        finally:
            db.close()

    app.dependency_overrides[get_db] = override_get_db
    return TestClient(app), engine, factory


def create_user(client, factory, email):
    password = "a-very-long-notification-password"
    created = client.post(
        "/api/auth/register",
        json={"email": email, "password": password},
    )
    assert created.status_code == 201
    login = client.post(
        "/api/auth/login",
        json={"email": email, "password": password},
    )
    assert login.status_code == 200
    with factory() as db:
        user = db.scalar(select(User).where(User.email == email))
        assert user is not None
        return {"Authorization": "Bearer " + login.json()["access_token"]}, user.id


def add_notification(factory, recipient_id, actor_id, message):
    with factory() as db:
        item = UserNotification(
            recipient_user_id=recipient_id,
            actor_user_id=actor_id,
            notification_type="assignment_created",
            title="New assignment",
            message=message,
            resource_type="news_assignment",
            resource_id="00000000-0000-0000-0000-000000000001",
            action_url="/newsroom/assignments",
        )
        db.add(item)
        db.commit()
        db.refresh(item)
        return item.id


def test_notifications_are_private_and_can_be_marked_read():
    client, engine, factory = setup_client()
    try:
        owner, owner_id = create_user(client, factory, "notification-owner@example.com")
        other, other_id = create_user(client, factory, "notification-other@example.com")
        notification_id = add_notification(factory, owner_id, other_id, "A story was assigned.")

        inbox = client.get("/api/notifications?unread_only=true", headers=owner)
        assert inbox.status_code == 200, inbox.text
        payload = inbox.json()
        assert payload["unread_count"] == 1
        assert len(payload["items"]) == 1
        assert payload["items"][0]["id"] == notification_id
        assert payload["items"][0]["actor_email"] == "notification-other@example.com"
        assert payload["items"][0]["is_read"] is False

        private_inbox = client.get("/api/notifications", headers=other)
        assert private_inbox.status_code == 200
        assert private_inbox.json()["items"] == []
        assert private_inbox.json()["unread_count"] == 0

        denied = client.patch(f"/api/notifications/{notification_id}/read", headers=other)
        assert denied.status_code == 404

        marked = client.patch(f"/api/notifications/{notification_id}/read", headers=owner)
        assert marked.status_code == 200
        assert marked.json()["updated_count"] == 1

        unread_after = client.get("/api/notifications?unread_only=true", headers=owner)
        assert unread_after.status_code == 200
        assert unread_after.json()["unread_count"] == 0
        assert unread_after.json()["items"] == []

        all_items = client.get("/api/notifications", headers=owner)
        assert all_items.json()["items"][0]["is_read"] is True
    finally:
        app.dependency_overrides.clear()
        Base.metadata.drop_all(bind=engine)
        engine.dispose()


def test_mark_all_reads_only_current_users_unread_notifications():
    client, engine, factory = setup_client()
    try:
        owner, owner_id = create_user(client, factory, "notification-bulk-owner@example.com")
        other, other_id = create_user(client, factory, "notification-bulk-other@example.com")
        first = add_notification(factory, owner_id, other_id, "First alert.")
        second = add_notification(factory, owner_id, other_id, "Second alert.")
        add_notification(factory, other_id, owner_id, "Other user's private alert.")

        bulk = client.post("/api/notifications/read-all", headers=owner)
        assert bulk.status_code == 200
        assert bulk.json()["updated_count"] == 2

        owner_inbox = client.get("/api/notifications", headers=owner).json()
        assert owner_inbox["unread_count"] == 0
        assert all(item["is_read"] for item in owner_inbox["items"])

        other_inbox = client.get("/api/notifications?unread_only=true", headers=other).json()
        assert other_inbox["unread_count"] == 1
        assert other_inbox["items"][0]["message"] == "Other user's private alert."

        with factory() as db:
            persisted = db.scalars(
                select(UserNotification).where(UserNotification.id.in_([first, second]))
            ).all()
            assert len(persisted) == 2
            assert all(item.read_at is not None for item in persisted)
    finally:
        app.dependency_overrides.clear()
        Base.metadata.drop_all(bind=engine)
        engine.dispose()


def test_comment_moderation_notifications_respect_independent_user_preference():
    client, engine, factory = setup_client()
    try:
        owner, owner_id = create_user(client, factory, "comment-alert-owner@example.com")
        actor, actor_id = create_user(client, factory, "comment-alert-moderator@example.com")

        defaults = client.get("/api/notifications/preferences", headers=owner)
        assert defaults.status_code == 200, defaults.text
        assert defaults.json()["comment_notifications"] is True

        disabled = client.put(
            "/api/notifications/preferences",
            headers=owner,
            json={"comment_notifications": False},
        )
        assert disabled.status_code == 200, disabled.text
        assert disabled.json()["comment_notifications"] is False
        # The comment preference is independent of every other notification category.
        assert disabled.json()["assignment_notifications"] is True

        with factory() as db:
            add_user_notification(
                db,
                recipient_user_id=owner_id,
                actor_user_id=actor_id,
                notification_type="comment_moderation_update",
                title="Comment moderation update",
                message="The comment was reviewed.",
                resource_type="news_comment",
                resource_id="00000000-0000-0000-0000-000000000101",
                action_url="/account/comments",
            )
            db.commit()

        muted_inbox = client.get("/api/notifications", headers=owner)
        assert muted_inbox.status_code == 200
        assert muted_inbox.json()["items"] == []

        # Disabling comment alerts must not suppress a different notification class.
        with factory() as db:
            add_user_notification(
                db,
                recipient_user_id=owner_id,
                actor_user_id=actor_id,
                notification_type="assignment_created",
                title="Assignment created",
                message="A newsroom assignment was created.",
                resource_type="news_assignment",
                resource_id="00000000-0000-0000-0000-000000000103",
                action_url="/newsroom/assignments",
            )
            db.commit()
        other_category_inbox = client.get("/api/notifications", headers=owner)
        assert other_category_inbox.status_code == 200
        assert len(other_category_inbox.json()["items"]) == 1
        assert other_category_inbox.json()["items"][0]["notification_type"] == "assignment_created"

        enabled = client.put(
            "/api/notifications/preferences",
            headers=owner,
            json={"comment_notifications": True},
        )
        assert enabled.status_code == 200
        assert enabled.json()["comment_notifications"] is True

        with factory() as db:
            add_user_notification(
                db,
                recipient_user_id=owner_id,
                actor_user_id=actor_id,
                notification_type="comment_moderation_update",
                title="Comment moderation update",
                message="The appeal was accepted and the comment returned to review.",
                resource_type="news_comment",
                resource_id="00000000-0000-0000-0000-000000000102",
                action_url="/account/comments",
            )
            db.commit()

        inbox = client.get("/api/notifications", headers=owner)
        assert inbox.status_code == 200, inbox.text
        assert len(inbox.json()["items"]) == 2
        notification = next(
            item for item in inbox.json()["items"]
            if item["notification_type"] == "comment_moderation_update"
        )
        assert any(item["notification_type"] == "assignment_created" for item in inbox.json()["items"])
        assert notification["notification_type"] == "comment_moderation_update"
        assert notification["resource_type"] == "news_comment"
        assert notification["action_url"] == "/account/comments"
        assert notification["actor_email"] == "comment-alert-moderator@example.com"

        other_inbox = client.get("/api/notifications", headers=actor)
        assert other_inbox.status_code == 200
        assert other_inbox.json()["items"] == []
    finally:
        app.dependency_overrides.clear()
        Base.metadata.drop_all(bind=engine)
        engine.dispose()
