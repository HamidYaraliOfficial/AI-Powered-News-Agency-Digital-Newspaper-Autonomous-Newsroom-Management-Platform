from fastapi.testclient import TestClient
from sqlalchemy import create_engine, select
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app.database import get_db
from app.main import app
from app.models import AuditEvent, Base, User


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


def test_audit_events_capture_auth_actions_without_credentials_and_are_admin_only():
    client, engine, session_factory = setup_client()
    try:
        registered = client.post(
            "/api/auth/register",
            json={"email": "audit-reader@example.com", "password": "a-very-long-audit-password"},
        )
        assert registered.status_code == 201
        request_id = registered.headers["x-request-id"]

        failed = client.post(
            "/api/auth/login",
            json={"email": "audit-reader@example.com", "password": "wrong-password"},
        )
        assert failed.status_code == 401

        logged_in = client.post(
            "/api/auth/login",
            json={"email": "audit-reader@example.com", "password": "a-very-long-audit-password"},
        )
        assert logged_in.status_code == 200
        reader_headers = {"Authorization": f"Bearer {logged_in.json()['access_token']}"}

        forbidden = client.get("/api/audit/events", headers=reader_headers)
        assert forbidden.status_code == 403

        with session_factory() as db:
            user = db.scalar(select(User).where(User.email == "audit-reader@example.com"))
            assert user is not None
            user.role = "super_admin"
            db.commit()

        admin_login = client.post(
            "/api/auth/login",
            json={"email": "audit-reader@example.com", "password": "a-very-long-audit-password"},
        )
        admin_headers = {"Authorization": f"Bearer {admin_login.json()['access_token']}"}
        response = client.get("/api/audit/events?limit=20", headers=admin_headers)
        assert response.status_code == 200

        actions = {event["action"] for event in response.json()}
        assert {"auth.register", "auth.login", "auth.login_failed"}.issubset(actions)

        registration_event = next(
            event for event in response.json() if event["action"] == "auth.register"
        )
        assert registration_event["request_id"] == request_id

        failed_event = next(
            event for event in response.json() if event["action"] == "auth.login_failed"
        )
        assert failed_event["outcome"] == "failure"
        metadata = failed_event["metadata_json"]
        assert metadata["reason"] == "invalid_credentials"
        assert len(metadata["account_fingerprint"]) == 64
        assert len(metadata["client_fingerprint"]) == 64
        assert metadata["account_fingerprint"] != "audit@example.com"

        serialized = str(response.json())
        assert "audit@example.com" not in serialized
        assert "a-very-long-audit-password" not in serialized
        assert "wrong-password" not in serialized
        assert "access_token" not in serialized
    finally:
        app.dependency_overrides.clear()
        Base.metadata.drop_all(bind=engine)
        engine.dispose()


def test_audit_filters_limit_and_does_not_expose_to_readers():
    client, engine, session_factory = setup_client()
    try:
        client.post(
            "/api/auth/register",
            json={"email": "filter-reader@example.com", "password": "a-very-long-password"},
        )
        login = client.post(
            "/api/auth/login",
            json={"email": "filter-reader@example.com", "password": "a-very-long-password"},
        )
        with session_factory() as db:
            user = db.scalar(select(User).where(User.email == "filter-reader@example.com"))
            user.role = "super_admin"
            db.commit()

        admin = client.post(
            "/api/auth/login",
            json={"email": "filter-reader@example.com", "password": "a-very-long-password"},
        )
        headers = {"Authorization": f"Bearer {admin.json()['access_token']}"}
        filtered = client.get("/api/audit/events?action=auth.register&limit=1", headers=headers)
        assert filtered.status_code == 200
        assert len(filtered.json()) == 1
        assert filtered.json()[0]["action"] == "auth.register"
    finally:
        app.dependency_overrides.clear()
        Base.metadata.drop_all(bind=engine)
        engine.dispose()
