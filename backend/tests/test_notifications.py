from fastapi.testclient import TestClient
from sqlalchemy import create_engine, select
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app.database import get_db
from app.main import app
from app.models import Base, User, UserNotification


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
