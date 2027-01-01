from fastapi.testclient import TestClient
from sqlalchemy import create_engine, select, func
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app.database import get_db
from app.main import app
from app.models import Base, Permission, Role, RolePermission, StaffMessage, StaffMessageMention, StaffMessageThread, User, UserNotification


def setup_client():
    engine = create_engine("sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool)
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


def create_staff(client, factory, email, role="reporter"):
    password = "a-long-message-test-password"
    response = client.post("/api/auth/register", json={"email": email, "password": password})
    assert response.status_code == 201, response.text
    with factory() as db:
        user = db.scalar(select(User).where(User.email == email))
        user.role = role
        role_row = db.scalar(select(Role).where(Role.slug == role))
        if role_row is None:
            role_row = Role(slug=role, display_name=role, description="Test staff role", is_system=True, is_active=True)
            db.add(role_row)
            db.flush()
        permission = db.scalar(select(Permission).where(Permission.slug == "staff_messages.use"))
        if permission is None:
            permission = Permission(
                slug="staff_messages.use", resource="staff_messages", action="use",
                description="Access staff conversations",
            )
            db.add(permission)
            db.flush()
        if db.get(RolePermission, (role_row.id, permission.id)) is None:
            db.add(RolePermission(role_id=role_row.id, permission_id=permission.id))
        user_id = user.id
        db.commit()
    login = client.post("/api/auth/login", json={"email": email, "password": password})
    assert login.status_code == 200, login.text
    return user_id, {"Authorization": "Bearer " + login.json()["access_token"]}


def test_staff_conversations_are_member_scoped_and_create_private_notifications():
    client, engine, factory = setup_client()
    try:
        sender_id, sender = create_staff(client, factory, "message-sender@example.com")
        recipient_id, recipient = create_staff(client, factory, "message-recipient@example.com")
        outsider_id, outsider = create_staff(client, factory, "message-outsider@example.com")

        directory = client.get("/api/staff-messages/staff", headers=sender)
        assert directory.status_code == 200, directory.text
        assert {item["id"] for item in directory.json()} >= {recipient_id, outsider_id}

        created = client.post(
            "/api/staff-messages/threads",
            headers=sender,
            json={"member_user_ids": [recipient_id], "title": "Editorial coordination"},
        )
        assert created.status_code == 201, created.text
        thread_id = created.json()["id"]
        assert created.json()["thread_type"] == "direct"
        assert created.json()["member_count"] == 2

        members = client.get(
            f"/api/staff-messages/threads/{thread_id}/members",
            headers=sender,
        )
        assert members.status_code == 200, members.text
        assert [item["id"] for item in members.json()] == [recipient_id]
        hidden_members = client.get(
            f"/api/staff-messages/threads/{thread_id}/members",
            headers=outsider,
        )
        assert hidden_members.status_code == 404

        sent = client.post(
            f"/api/staff-messages/threads/{thread_id}/messages",
            headers=sender,
            json={"body": "Please review the source note before the next editorial meeting."},
        )
        assert sent.status_code == 201, sent.text
        assert sent.json()["sender_user_id"] == sender_id

        inbox = client.get("/api/notifications", headers=recipient)
        assert inbox.status_code == 200, inbox.text
        assert len(inbox.json()["items"]) == 1
        assert inbox.json()["items"][0]["notification_type"] == "staff_message_received"
        assert inbox.json()["items"][0]["resource_id"] == thread_id

        private_list = client.get("/api/staff-messages/threads", headers=outsider)
        assert private_list.status_code == 200
        assert private_list.json() == []
        private_messages = client.get(
            f"/api/staff-messages/threads/{thread_id}/messages", headers=outsider
        )
        assert private_messages.status_code == 404

        messages = client.get(
            f"/api/staff-messages/threads/{thread_id}/messages", headers=recipient
        )
        assert messages.status_code == 200, messages.text
        assert len(messages.json()["items"]) == 1
        assert messages.json()["items"][0]["body"].startswith("Please review")

        thread_list = client.get("/api/staff-messages/threads", headers=recipient)
        assert thread_list.status_code == 200
        assert thread_list.json()[0]["unread_count"] == 0

        with factory() as db:
            assert db.scalar(select(func.count(StaffMessage.id))) == 1
            assert db.scalar(select(func.count(UserNotification.id)).where(
                UserNotification.recipient_user_id == outsider_id
            )) == 0
    finally:
        app.dependency_overrides.clear()
        Base.metadata.drop_all(bind=engine)
        engine.dispose()


def test_notification_preferences_control_staff_message_alerts():
    client, engine, factory = setup_client()
    try:
        sender_id, sender = create_staff(client, factory, "message-prefs-sender@example.com")
        recipient_id, recipient = create_staff(client, factory, "message-prefs-recipient@example.com")
        thread = client.post(
            "/api/staff-messages/threads",
            headers=sender,
            json={"member_user_ids": [recipient_id]},
        )
        assert thread.status_code == 201, thread.text
        thread_id = thread.json()["id"]

        saved = client.put(
            "/api/notifications/preferences",
            headers=recipient,
            json={"message_notifications": False},
        )
        assert saved.status_code == 200, saved.text
        assert saved.json()["message_notifications"] is False

        sent = client.post(
            f"/api/staff-messages/threads/{thread_id}/messages",
            headers=sender,
            json={"body": "A message for @message-prefs-recipient@example.com that should not create an in-app notification."},
        )
        assert sent.status_code == 201, sent.text
        inbox = client.get("/api/notifications", headers=recipient)
        assert inbox.status_code == 200
        assert inbox.json()["items"] == []
    finally:
        app.dependency_overrides.clear()
        Base.metadata.drop_all(bind=engine)
        engine.dispose()


def test_reader_cannot_open_or_enumerate_staff_conversations():
    client, engine, factory = setup_client()
    try:
        response = client.post("/api/auth/register", json={
            "email": "message-reader@example.com",
            "password": "a-long-message-reader-password",
        })
        assert response.status_code == 201
        login = client.post("/api/auth/login", json={
            "email": "message-reader@example.com",
            "password": "a-long-message-reader-password",
        })
        headers = {"Authorization": "Bearer " + login.json()["access_token"]}
        denied = client.get("/api/staff-messages/threads", headers=headers)
        assert denied.status_code == 403
    finally:
        app.dependency_overrides.clear()
        Base.metadata.drop_all(bind=engine)
        engine.dispose()


def test_staff_message_mentions_are_membership_scoped_and_create_private_mention_alerts():
    client, engine, factory = setup_client()
    try:
        sender_id, sender = create_staff(client, factory, "mention-sender@example.com")
        recipient_id, recipient = create_staff(client, factory, "mention-recipient@example.com")
        outsider_id, outsider = create_staff(client, factory, "mention-outsider@example.com")

        thread = client.post(
            "/api/staff-messages/threads",
            headers=sender,
            json={"member_user_ids": [recipient_id], "title": "Mention permissions"},
        )
        assert thread.status_code == 201, thread.text
        thread_id = thread.json()["id"]

        sent = client.post(
            f"/api/staff-messages/threads/{thread_id}/messages",
            headers=sender,
            json={"body": "Please review this source and reply to @mention-recipient@example.com."},
        )
        assert sent.status_code == 201, sent.text
        assert sent.json()["sender_user_id"] == sender_id

        recipient_inbox = client.get("/api/notifications", headers=recipient)
        assert recipient_inbox.status_code == 200, recipient_inbox.text
        assert len(recipient_inbox.json()["items"]) == 1
        notification = recipient_inbox.json()["items"][0]
        assert notification["notification_type"] == "staff_message_mention"
        assert notification["resource_id"] == thread_id
        assert "نام برده" in notification["title"]

        outsider_inbox = client.get("/api/notifications", headers=outsider)
        assert outsider_inbox.status_code == 200
        assert outsider_inbox.json()["items"] == []

        with factory() as db:
            mentions = db.scalars(
                select(StaffMessageMention).where(
                    StaffMessageMention.message_id == sent.json()["id"]
                )
            ).all()
            assert len(mentions) == 1
            assert mentions[0].mentioned_user_id == recipient_id
            assert mentions[0].thread_id == thread_id

        # A non-member address is rejected generically. The failed message,
        # mention and notification are all rolled back.
        denied = client.post(
            f"/api/staff-messages/threads/{thread_id}/messages",
            headers=sender,
            json={"body": "Please involve @mention-outsider@example.com in this private thread."},
        )
        assert denied.status_code == 422
        assert "active member" in denied.json()["detail"]

        with factory() as db:
            assert db.scalar(select(func.count(StaffMessage.id))) == 1
            assert db.scalar(select(func.count(StaffMessageMention.id))) == 1
            assert db.scalar(
                select(func.count(UserNotification.id)).where(
                    UserNotification.recipient_user_id == outsider_id
                )
            ) == 0
    finally:
        app.dependency_overrides.clear()
        Base.metadata.drop_all(bind=engine)
        engine.dispose()
