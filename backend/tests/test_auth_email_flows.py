from datetime import datetime, timedelta, timezone
from urllib.parse import parse_qs, urlparse

from fastapi.testclient import TestClient
from sqlalchemy import create_engine, select
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app.config import settings
from app.database import get_db
from app.main import app
from app.models import AuthActionToken, Base, User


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


def extract_token(email_message: str) -> str:
    links = [word for word in email_message.split() if "/verify-email?" in word or "/reset-password?" in word]
    assert links, "Email body must contain the expected one-time link"
    token = parse_qs(urlparse(links[-1]).query)["token"][0]
    assert len(token) >= 40
    assert "\\" not in token
    assert "If you did not" not in token
    return token


def test_email_verification_requires_valid_one_time_token(monkeypatch):
    client, engine, session_factory = setup_client()
    sent_emails = []
    monkeypatch.setattr(settings, "require_email_verification", True)
    monkeypatch.setattr(settings, "smtp_host", "mail.example.test")
    monkeypatch.setattr(settings, "smtp_from_email", "no-reply@example.com")
    monkeypatch.setattr("app.auth.send_email", lambda recipient, subject, body: sent_emails.append((recipient, subject, body)))
    try:
        registered = client.post(
            "/api/auth/register",
            json={"email": "verify@example.com", "password": "a-very-long-verify-password"},
        )
        assert registered.status_code == 201
        assert registered.json()["email_verified"] is False
        assert len(sent_emails) == 1

        wrong_password = client.post(
            "/api/auth/login",
            json={"email": "verify@example.com", "password": "not-the-right-password"},
        )
        assert wrong_password.status_code == 401
        unverified = client.post(
            "/api/auth/login",
            json={"email": "verify@example.com", "password": "a-very-long-verify-password"},
        )
        assert unverified.status_code == 403

        token = extract_token(sent_emails[0][2])
        verified = client.post("/api/auth/verify-email", json={"token": token})
        assert verified.status_code == 200
        assert verified.json()["message"].startswith("Email address verified")

        replay = client.post("/api/auth/verify-email", json={"token": token})
        assert replay.status_code == 400

        logged_in = client.post(
            "/api/auth/login",
            json={"email": "verify@example.com", "password": "a-very-long-verify-password"},
        )
        assert logged_in.status_code == 200

        with session_factory() as db:
            user = db.scalar(select(User).where(User.email == "verify@example.com"))
            assert user is not None
            assert user.email_verified is True
            tokens = db.scalars(select(AuthActionToken)).all()
            assert len(tokens) == 1
            assert tokens[0].token_digest != token
            assert tokens[0].consumed_at is not None
    finally:
        app.dependency_overrides.clear()
        Base.metadata.drop_all(bind=engine)
        engine.dispose()


def test_password_reset_is_generic_one_time_and_revokes_existing_sessions(monkeypatch):
    client, engine, session_factory = setup_client()
    sent_emails = []
    monkeypatch.setattr(settings, "require_email_verification", False)
    monkeypatch.setattr(settings, "smtp_host", "mail.example.test")
    monkeypatch.setattr(settings, "smtp_from_email", "no-reply@example.com")
    monkeypatch.setattr("app.auth.send_email", lambda recipient, subject, body: sent_emails.append((recipient, subject, body)))
    try:
        registered = client.post(
            "/api/auth/register",
            json={"email": "reset@example.com", "password": "a-very-long-original-password"},
        )
        assert registered.status_code == 201
        # Registration has a verification message because SMTP delivery is configured.
        assert len(sent_emails) == 1

        login = client.post(
            "/api/auth/login",
            json={"email": "reset@example.com", "password": "a-very-long-original-password"},
        )
        assert login.status_code == 200
        old_access_token = login.json()["access_token"]

        with session_factory() as db:
            user = db.scalar(select(User).where(User.email == "reset@example.com"))
            assert user is not None
            user.login_failed_attempts = 10
            user.login_last_failed_at = datetime.now(timezone.utc)
            user.login_locked_until = datetime.now(timezone.utc) + timedelta(minutes=15)
            db.commit()

        unknown = client.post(
            "/api/auth/password/forgot",
            json={"email": "unknown@example.com"},
        )
        known = client.post(
            "/api/auth/password/forgot",
            json={"email": "reset@example.com"},
        )
        assert unknown.status_code == known.status_code == 200
        assert unknown.json() == known.json()
        assert len(sent_emails) == 2

        reset_token = extract_token(sent_emails[-1][2])
        reset = client.post(
            "/api/auth/password/reset",
            json={
                "token": reset_token,
                "new_password": "a-different-long-password",
            },
        )
        assert reset.status_code == 200
        assert client.get(
            "/api/auth/me",
            headers={"Authorization": f"Bearer {old_access_token}"},
        ).status_code == 401

        replay = client.post(
            "/api/auth/password/reset",
            json={
                "token": reset_token,
                "new_password": "a-third-long-password",
            },
        )
        assert replay.status_code == 400

        old_password_login = client.post(
            "/api/auth/login",
            json={"email": "reset@example.com", "password": "a-very-long-original-password"},
        )
        new_password_login = client.post(
            "/api/auth/login",
            json={"email": "reset@example.com", "password": "a-different-long-password"},
        )
        assert old_password_login.status_code == 401
        assert new_password_login.status_code == 200

        with session_factory() as db:
            user = db.scalar(select(User).where(User.email == "reset@example.com"))
            assert user is not None
            assert user.login_failed_attempts == 0
            assert user.login_locked_until is None
            assert user.login_last_failed_at is None
            records = db.scalars(
                select(AuthActionToken).where(AuthActionToken.purpose == "password_reset")
            ).all()
            assert len(records) == 1
            assert records[0].consumed_at is not None
    finally:
        app.dependency_overrides.clear()
        Base.metadata.drop_all(bind=engine)
        engine.dispose()


def test_resend_verification_does_not_disclose_account_existence(monkeypatch):
    client, engine, session_factory = setup_client()
    sent_emails = []
    monkeypatch.setattr(settings, "smtp_host", "mail.example.test")
    monkeypatch.setattr(settings, "smtp_from_email", "no-reply@example.com")
    monkeypatch.setattr("app.auth.send_email", lambda recipient, subject, body: sent_emails.append((recipient, subject, body)))
    try:
        client.post(
            "/api/auth/register",
            json={"email": "resend@example.com", "password": "a-very-long-resend-password"},
        )
        existing = client.post(
            "/api/auth/verification/resend",
            json={"email": "resend@example.com"},
        )
        missing = client.post(
            "/api/auth/verification/resend",
            json={"email": "nobody@example.com"},
        )
        assert existing.status_code == missing.status_code == 200
        assert existing.json() == missing.json()
        assert len(sent_emails) == 2
    finally:
        app.dependency_overrides.clear()
        Base.metadata.drop_all(bind=engine)
        engine.dispose()
