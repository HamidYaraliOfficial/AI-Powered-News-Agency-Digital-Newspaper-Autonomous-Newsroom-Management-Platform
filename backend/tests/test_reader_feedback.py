from cryptography.fernet import Fernet
from fastapi.testclient import TestClient
import pytest
from sqlalchemy import create_engine, select
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app.config import settings
from app.database import get_db
from app.main import app
from app.models import (
    Base, Permission, ReaderFeedback, ReaderFeedbackEvent, Role,
    RolePermission, User, UserNotification,
)


@pytest.fixture(autouse=True)
def configure_feedback_key(monkeypatch):
    monkeypatch.setattr(settings, "feedback_pii_encryption_key", Fernet.generate_key().decode("ascii"))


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


def register_user(client, factory, email, password, role):
    response = client.post("/api/auth/register", json={"email": email, "password": password})
    assert response.status_code == 201, response.text
    with factory() as db:
        user = db.scalar(select(User).where(User.email == email))
        assert user is not None
        user.role = role
        db.commit()
        user_id = user.id
    login = client.post("/api/auth/login", json={"email": email, "password": password})
    assert login.status_code == 200, login.text
    return user_id, {"Authorization": f"Bearer {login.json()['access_token']}"}


def grant_feedback_permission(factory, user_id):
    with factory() as db:
        role = db.scalar(select(Role).where(Role.slug == "section_editor"))
        if role is None:
            role = Role(
                slug="section_editor",
                display_name="Section editor",
                description="Feedback manager",
                is_system=True,
                is_active=True,
            )
            db.add(role)
            db.flush()
        permission = db.scalar(select(Permission).where(Permission.slug == "feedback.manage"))
        if permission is None:
            permission = Permission(
                slug="feedback.manage",
                resource="feedback",
                action="manage",
                description="Manage reader feedback",
            )
            db.add(permission)
            db.flush()
        if db.get(RolePermission, (role.id, permission.id)) is None:
            db.add(RolePermission(role_id=role.id, permission_id=permission.id))
        account = db.get(User, user_id)
        assert account is not None
        account.role = "section_editor"
        db.commit()


def feedback_payload():
    return {
        "feedback_type": "correction",
        "title": "Incorrect date in the published story",
        "message": "The article appears to describe the event as taking place on the wrong date. Please verify it against the original source.",
        "contact_email": "reader@example.com",
        "contact_consent": True,
    }


def test_public_feedback_is_encrypted_and_tracking_exposes_only_public_history():
    client, engine, factory = setup_client()
    try:
        created = client.post("/api/reader-feedback", json=feedback_payload())
        assert created.status_code == 201, created.text
        tracking_code = created.json()["tracking_code"]
        assert tracking_code.startswith("DF-")
        with factory() as db:
            item = db.scalar(select(ReaderFeedback))
            event = db.scalar(select(ReaderFeedbackEvent))
            assert item is not None and event is not None
            assert item.tracking_digest != tracking_code
            assert len(item.tracking_digest) == 64
            assert item.title_ciphertext != feedback_payload()["title"]
            assert item.message_ciphertext != feedback_payload()["message"]
            assert item.contact_email_ciphertext != feedback_payload()["contact_email"]
        tracked = client.post("/api/reader-feedback/track", json={"tracking_code": tracking_code})
        assert tracked.status_code == 200, tracked.text
        public_data = tracked.json()
        assert public_data["status"] == "received"
        assert public_data["history"][0]["message"]
        for key in ("title", "message", "contact_email", "internal_note", "tracking_digest", "assigned_to_user_id"):
            assert key not in public_data
        invalid = client.post("/api/reader-feedback/track", json={"tracking_code": "DF-" + "x" * 50})
        assert invalid.status_code == 404
        no_consent = feedback_payload()
        no_consent["contact_consent"] = False
        assert client.post("/api/reader-feedback", json=no_consent).status_code == 422
    finally:
        app.dependency_overrides.clear()
        Base.metadata.drop_all(bind=engine)
        engine.dispose()


def test_feedback_management_requires_permission_and_records_assignment_status_and_private_history():
    client, engine, factory = setup_client()
    try:
        created = client.post("/api/reader-feedback", json=feedback_payload())
        assert created.status_code == 201, created.text
        tracking_code = created.json()["tracking_code"]
        reporter_id, reporter_headers = register_user(
            client, factory, "feedback-reporter@example.com", "a-long-feedback-reporter-password", "reporter"
        )
        assert client.get("/api/reader-feedback", headers=reporter_headers).status_code == 403
        editor_id, _ = register_user(
            client, factory, "feedback-editor@example.com", "a-long-feedback-editor-password", "section_editor"
        )
        grant_feedback_permission(factory, editor_id)
        manager_id, _ = register_user(
            client, factory, "feedback-owner@example.com", "a-long-feedback-owner-password", "section_editor"
        )
        grant_feedback_permission(factory, manager_id)
        login = client.post("/api/auth/login", json={"email": "feedback-editor@example.com", "password": "a-long-feedback-editor-password"})
        editor_headers = {"Authorization": f"Bearer {login.json()['access_token']}"}
        queue = client.get("/api/reader-feedback", headers=editor_headers)
        assert queue.status_code == 200, queue.text
        item = queue.json()["items"][0]
        assert item["title"] == feedback_payload()["title"]
        assert item["contact_email"] == feedback_payload()["contact_email"]
        updated = client.patch(
            "/api/reader-feedback/" + item["id"],
            headers=editor_headers,
            json={
                "assigned_to_user_id": manager_id,
                "status": "triaged",
                "public_message": "درخواست شما برای بررسی اولیه دسته‌بندی شد.",
                "internal_note": "Private review note; this must not appear in public tracking.",
            },
        )
        assert updated.status_code == 200, updated.text
        assert updated.json()["status"] == "triaged"
        assert updated.json()["history"][-1]["internal_note"].startswith("Private review note")
        with factory() as db:
            notice = db.scalar(select(UserNotification).where(UserNotification.recipient_user_id == manager_id))
            assert notice is not None and notice.notification_type == "feedback_assigned"
        tracked = client.post("/api/reader-feedback/track", json={"tracking_code": tracking_code})
        assert tracked.status_code == 200
        assert tracked.json()["status"] == "triaged"
        assert "Private review note" not in str(tracked.json())
        assert "reader@example.com" not in str(tracked.json())
        assert client.patch(
            "/api/reader-feedback/" + item["id"], headers=editor_headers, json={"status": "received"}
        ).status_code == 409
        assert client.patch(
            "/api/reader-feedback/" + item["id"], headers=editor_headers, json={"status": "resolved"}
        ).status_code == 422
        resolved = client.patch(
            "/api/reader-feedback/" + item["id"],
            headers=editor_headers,
            json={"status": "resolved", "public_resolution": "The newsroom corrected the date in the published article."},
        )
        assert resolved.status_code == 200, resolved.text
        tracked_resolved = client.post("/api/reader-feedback/track", json={"tracking_code": tracking_code})
        assert tracked_resolved.json()["status"] == "resolved"
        assert tracked_resolved.json()["public_resolution"] == "The newsroom corrected the date in the published article."
    finally:
        app.dependency_overrides.clear()
        Base.metadata.drop_all(bind=engine)
        engine.dispose()


def test_reader_feedback_fails_closed_without_a_dedicated_encryption_key(monkeypatch):
    client, engine, factory = setup_client()
    try:
        monkeypatch.setattr(settings, "feedback_pii_encryption_key", "")
        result = client.post("/api/reader-feedback", json=feedback_payload())
        assert result.status_code == 503
        with factory() as db:
            assert db.scalar(select(ReaderFeedback)) is None
    finally:
        app.dependency_overrides.clear()
        Base.metadata.drop_all(bind=engine)
        engine.dispose()
