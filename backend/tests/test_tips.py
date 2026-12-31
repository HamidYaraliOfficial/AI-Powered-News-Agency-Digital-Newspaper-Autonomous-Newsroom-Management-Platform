from fastapi.testclient import TestClient
import pytest
from sqlalchemy import create_engine, select
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app.config import settings
from app.database import get_db
from app.main import app
from app.models import Base, NewsTip, User


@pytest.fixture(autouse=True)
def configure_test_encryption_key(monkeypatch):
    monkeypatch.setattr(
        settings,
        "tip_pii_encryption_key",
        "MDAwMDAwMDAwMDAwMDAwMDAwMDAwMDAwMDAwMDAwMDA=",
    )


def setup_client():
    engine = create_engine(
        "sqlite://",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    TestingSessionLocal = sessionmaker(bind=engine, autoflush=False, autocommit=False)
    Base.metadata.create_all(bind=engine)

    def override_get_db():
        db = TestingSessionLocal()
        try:
            yield db
        finally:
            db.close()

    app.dependency_overrides[get_db] = override_get_db
    return TestClient(app), engine, TestingSessionLocal


def create_role_user(client, session_factory, email, password, role):
    registered = client.post(
        "/api/auth/register",
        json={"email": email, "password": password},
    )
    assert registered.status_code == 201
    with session_factory() as db:
        user = db.scalar(select(User).where(User.email == email))
        assert user is not None
        user.role = role
        db.commit()
    login = client.post(
        "/api/auth/login",
        json={"email": email, "password": password},
    )
    assert login.status_code == 200
    return {"Authorization": f"Bearer {login.json()['access_token']}"}


def tip_payload():
    return {
        "reporter_name": "Confidential source",
        "contact_email": "source@example.com",
        "title": "A test tip for a confidential newsroom investigation",
        "description": (
            "This is synthetic test material submitted to verify confidential intake, "
            "tracking-code handling and the public/private status boundary."
        ),
        "category": "public-accountability",
        "event_location": "Example City",
        "confidentiality": True,
        "consent": True,
    }


def test_tip_tracking_code_is_digest_only_and_public_status_hides_personal_data():
    client, engine, session_factory = setup_client()
    try:
        missing_consent = tip_payload()
        missing_consent["consent"] = False
        rejected = client.post("/api/tips", json=missing_consent)
        assert rejected.status_code == 422

        submitted = client.post("/api/tips", json=tip_payload())
        assert submitted.status_code == 201
        created = submitted.json()
        tracking_code = created["tracking_code"]
        assert created["status"] == "received"
        assert len(tracking_code) >= 40

        with session_factory() as db:
            tip = db.scalar(select(NewsTip))
            assert tip is not None
            assert tip.tracking_digest != tracking_code
            assert len(tip.tracking_digest) == 64
            assert tip.consent_at is not None
            assert tip.reporter_name_ciphertext != "Confidential source"
            assert tip.contact_email_ciphertext != "source@example.com"
            assert tip.title_ciphertext != tip_payload()["title"]
            assert tip.description_ciphertext != tip_payload()["description"]
            assert tip.event_location_ciphertext != "Example City"

        status_response = client.get(f"/api/tips/status/{tracking_code}")
        assert status_response.status_code == 200
        assert status_response.json()["status"] == "received"
        assert "contact_email" not in status_response.json()
        assert "reporter_name" not in status_response.json()
        assert "description" not in status_response.json()
        assert "internal_note" not in status_response.json()

        unknown = client.get("/api/tips/status/" + ("x" * 48))
        assert unknown.status_code == 404
    finally:
        app.dependency_overrides.clear()
        Base.metadata.drop_all(bind=engine)
        engine.dispose()


def test_tip_queue_and_sensitive_details_have_separate_permissions():
    client, engine, session_factory = setup_client()
    try:
        submitted = client.post("/api/tips", json=tip_payload())
        assert submitted.status_code == 201
        tracking_code = submitted.json()["tracking_code"]

        editor_headers = create_role_user(
            client,
            session_factory,
            "tip-editor@example.com",
            "a-very-long-tip-editor-password",
            "section_editor",
        )
        admin_headers = create_role_user(
            client,
            session_factory,
            "tip-admin@example.com",
            "a-very-long-tip-admin-password",
            "super_admin",
        )

        queue = client.get("/api/tips/inbox", headers=editor_headers)
        assert queue.status_code == 200
        assert len(queue.json()) == 1
        queue_item = queue.json()[0]
        assert queue_item["confidentiality"] is True
        assert queue_item["title"] is None
        assert queue_item["event_location"] is None
        assert "contact_email" not in queue_item
        assert "description" not in queue_item

        tip_id = queue_item["id"]
        denied_details = client.get(
            f"/api/tips/{tip_id}/details",
            headers=editor_headers,
        )
        assert denied_details.status_code == 403

        updated = client.patch(
            f"/api/tips/{tip_id}/status",
            headers=editor_headers,
            json={
                "status": "under_investigation",
                "public_note": "The newsroom has started an initial review.",
                "internal_note": "Synthetic internal note for access-control testing.",
            },
        )
        assert updated.status_code == 200
        assert updated.json()["status"] == "under_investigation"
        assert "internal_note" not in updated.json()

        public_status = client.get(f"/api/tips/status/{tracking_code}")
        assert public_status.status_code == 200
        assert public_status.json()["status"] == "under_investigation"
        assert public_status.json()["public_note"] == "The newsroom has started an initial review."
        assert "internal_note" not in public_status.json()

        allowed_details = client.get(
            f"/api/tips/{tip_id}/details",
            headers=admin_headers,
        )
        assert allowed_details.status_code == 200
        assert allowed_details.json()["contact_email"] == "source@example.com"
        assert allowed_details.json()["internal_note"] == "Synthetic internal note for access-control testing."
    finally:
        app.dependency_overrides.clear()
        Base.metadata.drop_all(bind=engine)
        engine.dispose()



def test_private_tip_submission_fails_closed_without_encryption_key(monkeypatch):
    client, engine, session_factory = setup_client()
    try:
        monkeypatch.setattr(settings, "tip_pii_encryption_key", "")
        response = client.post("/api/tips", json=tip_payload())
        assert response.status_code == 503
        with session_factory() as db:
            assert db.scalar(select(NewsTip)) is None
    finally:
        app.dependency_overrides.clear()
        Base.metadata.drop_all(bind=engine)
        engine.dispose()
