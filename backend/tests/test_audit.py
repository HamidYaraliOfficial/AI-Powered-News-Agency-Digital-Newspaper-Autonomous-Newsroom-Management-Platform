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



def test_auth_security_dashboard_is_super_admin_only_and_masks_account_identifiers():
    client, engine, session_factory = setup_client()
    try:
        target_email = "target-account@example.com"
        target_password = "a-long-target-account-password"
        admin_email = "security-dashboard-admin@example.com"
        admin_password = "a-long-security-dashboard-password"
        reader_email = "security-dashboard-reader@example.com"
        reader_password = "a-long-security-reader-password"

        target_registered = client.post(
            "/api/auth/register",
            json={"email": target_email, "password": target_password},
        )
        admin_registered = client.post(
            "/api/auth/register",
            json={"email": admin_email, "password": admin_password},
        )
        reader_registered = client.post(
            "/api/auth/register",
            json={"email": reader_email, "password": reader_password},
        )
        assert target_registered.status_code == admin_registered.status_code == reader_registered.status_code == 201

        for _ in range(5):
            failed = client.post(
                "/api/auth/login",
                json={"email": target_email, "password": "wrong-target-password"},
            )
            assert failed.status_code == 401

        blocked = client.post(
            "/api/auth/login",
            json={"email": target_email, "password": target_password},
        )
        assert blocked.status_code == 401

        with session_factory() as db:
            admin = db.scalar(select(User).where(User.email == admin_email))
            assert admin is not None
            admin.role = "super_admin"
            db.commit()

        admin_login = client.post(
            "/api/auth/login",
            json={"email": admin_email, "password": admin_password},
        )
        reader_login = client.post(
            "/api/auth/login",
            json={"email": reader_email, "password": reader_password},
        )
        assert admin_login.status_code == reader_login.status_code == 200
        admin_headers = {"Authorization": f"Bearer {admin_login.json()['access_token']}"}
        reader_headers = {"Authorization": f"Bearer {reader_login.json()['access_token']}"}

        forbidden = client.get("/api/audit/auth-security", headers=reader_headers)
        assert forbidden.status_code == 403

        response = client.get("/api/audit/auth-security?period_hours=24", headers=admin_headers)
        assert response.status_code == 200, response.text
        dashboard = response.json()
        assert dashboard["period_hours"] == 24
        assert dashboard["failed_logins"] == 5
        assert dashboard["lockout_events"] == 1
        assert dashboard["blocked_attempts"] == 1
        assert dashboard["active_locked_accounts"] == 1
        assert dashboard["sampled_event_count"] == 7
        assert dashboard["event_sample_truncated"] is False

        assert len(dashboard["locked_accounts"]) == 1
        locked = dashboard["locked_accounts"][0]
        assert locked["masked_email"].startswith("t")
        assert "@" in locked["masked_email"]
        assert locked["masked_email"] != target_email
        assert locked["failed_attempts"] == 5
        assert locked["locked_until"]

        assert len(dashboard["top_account_fingerprints"]) == 1
        account_metric = dashboard["top_account_fingerprints"][0]
        assert len(account_metric["fingerprint_prefix"]) == 16
        assert account_metric["event_count"] == 6
        assert account_metric["failed_attempts"] == 5
        assert account_metric["lockout_events"] == 1
        assert account_metric["blocked_attempts"] == 1

        assert len(dashboard["top_client_fingerprints"]) == 1
        client_metric = dashboard["top_client_fingerprints"][0]
        assert len(client_metric["fingerprint_prefix"]) == 16
        assert client_metric["event_count"] == 6

        serialized = response.text
        assert target_email not in serialized
        assert admin_email not in serialized
        assert reader_email not in serialized
        assert "testclient" not in serialized
        assert "127.0.0.1" not in serialized

        invalid_window = client.get("/api/audit/auth-security?period_hours=0", headers=admin_headers)
        assert invalid_window.status_code == 422
    finally:
        app.dependency_overrides.clear()
        Base.metadata.drop_all(bind=engine)
        engine.dispose()
