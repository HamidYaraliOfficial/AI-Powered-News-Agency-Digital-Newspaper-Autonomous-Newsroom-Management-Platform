from datetime import datetime, timedelta, timezone

from fastapi.testclient import TestClient
from sqlalchemy import create_engine, select
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app.database import get_db
from app.main import app
from app.models import AuditEvent, Base, User


def build_client():
    engine = create_engine(
        "sqlite://",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    testing_session_local = sessionmaker(bind=engine, autoflush=False, autocommit=False)
    Base.metadata.create_all(bind=engine)

    def override_get_db():
        db = testing_session_local()
        try:
            yield db
        finally:
            db.close()

    app.dependency_overrides[get_db] = override_get_db
    return TestClient(app), engine


def test_register_login_me_and_refresh_rotation():
    client, engine = build_client()
    try:
        registered = client.post(
            "/api/auth/register",
            json={"email": "editor@example.com", "password": "a-very-long-test-password"},
        )
        assert registered.status_code == 201
        assert registered.json()["role"] == "reader"
        assert "password_hash" not in registered.json()

        duplicate = client.post(
            "/api/auth/register",
            json={"email": "EDITOR@example.com", "password": "a-very-long-test-password"},
        )
        assert duplicate.status_code == 409

        login = client.post(
            "/api/auth/login",
            json={"email": "editor@example.com", "password": "a-very-long-test-password"},
        )
        assert login.status_code == 200
        access_token = login.json()["access_token"]
        old_refresh = client.cookies.get("refresh_token")
        assert old_refresh
        assert "refresh_token" not in login.json()

        profile = client.get(
            "/api/auth/me",
            headers={"Authorization": f"Bearer {access_token}"},
        )
        assert profile.status_code == 200
        assert profile.json()["email"] == "editor@example.com"

        csrf = client.cookies.get("csrf_token")
        refreshed = client.post("/api/auth/refresh", headers={"X-CSRF-Token": csrf})
        assert refreshed.status_code == 200
        assert refreshed.json()["access_token"] != access_token
        new_refresh = client.cookies.get("refresh_token")
        assert new_refresh and new_refresh != old_refresh

        client.cookies.set("refresh_token", old_refresh, path="/api/auth")
        replay = client.post(
            "/api/auth/refresh",
            headers={"X-CSRF-Token": client.cookies.get("csrf_token")},
        )
        assert replay.status_code == 401
    finally:
        app.dependency_overrides.clear()
        Base.metadata.drop_all(bind=engine)
        engine.dispose()


def test_login_rejects_invalid_credentials_and_me_requires_token():
    client, engine = build_client()
    try:
        unauthenticated = client.get("/api/auth/me")
        assert unauthenticated.status_code == 401

        client.post(
            "/api/auth/register",
            json={"email": "reader@example.com", "password": "a-very-long-test-password"},
        )
        invalid = client.post(
            "/api/auth/login",
            json={"email": "reader@example.com", "password": "incorrect-password"},
        )
        assert invalid.status_code == 401
        assert invalid.json()["detail"] == "Invalid email or password"
    finally:
        app.dependency_overrides.clear()
        Base.metadata.drop_all(bind=engine)
        engine.dispose()


def test_refresh_requires_csrf_proof():
    client, engine = build_client()
    try:
        client.post(
            "/api/auth/register",
            json={"email": "csrf@example.com", "password": "a-very-long-test-password"},
        )
        login = client.post(
            "/api/auth/login",
            json={"email": "csrf@example.com", "password": "a-very-long-test-password"},
        )
        assert login.status_code == 200
        response = client.post("/api/auth/refresh")
        assert response.status_code == 403
    finally:
        app.dependency_overrides.clear()
        Base.metadata.drop_all(bind=engine)
        engine.dispose()



def test_logout_revokes_access_token_and_sets_cookie_scopes():
    client, engine = build_client()
    try:
        client.post(
            "/api/auth/register",
            json={"email": "logout@example.com", "password": "a-very-long-test-password"},
        )
        login = client.post(
            "/api/auth/login",
            json={"email": "logout@example.com", "password": "a-very-long-test-password"},
        )
        assert login.status_code == 200
        access_token = login.json()["access_token"]

        cookies = login.headers.get_list("set-cookie")
        refresh_cookie = next(value for value in cookies if value.startswith("refresh_token="))
        csrf_cookie = next(value for value in cookies if value.startswith("csrf_token="))
        assert "httponly" in refresh_cookie.lower()
        assert "path=/api/auth" in refresh_cookie.lower()
        assert "httponly" not in csrf_cookie.lower()
        assert "path=/" in csrf_cookie.lower()

        csrf = client.cookies.get("csrf_token")
        logout = client.post("/api/auth/logout", headers={"X-CSRF-Token": csrf})
        assert logout.status_code == 204

        profile = client.get(
            "/api/auth/me",
            headers={"Authorization": f"Bearer {access_token}"},
        )
        assert profile.status_code == 401
    finally:
        app.dependency_overrides.clear()
        Base.metadata.drop_all(bind=engine)
        engine.dispose()



def test_initial_super_admin_creation_is_cli_only_and_hashes_password():
    import pytest
    from sqlalchemy.orm import sessionmaker

    from app.admin_cli import create_initial_super_admin
    from app.security import verify_password
    from app.models import Role, UserRole

    client, engine = build_client()
    try:
        testing_session_local = sessionmaker(bind=engine, autoflush=False, autocommit=False)
        with testing_session_local() as db:
            db.add(
                Role(
                    slug="super_admin",
                    display_name="Super administrator",
                    description="Initial administrator role",
                    is_system=True,
                    is_active=True,
                )
            )
            db.commit()
            admin = create_initial_super_admin(
                db,
                "FIRST.ADMIN@example.com",
                "a-very-long-administrator-password",
            )
            assert admin.email == "first.admin@example.com"
            assert admin.role == "super_admin"
            assert admin.password_hash != "a-very-long-administrator-password"
            assert verify_password("a-very-long-administrator-password", admin.password_hash)
            assert db.query(UserRole).filter(UserRole.user_id == admin.id).count() == 1

            with pytest.raises(ValueError, match="already exists"):
                create_initial_super_admin(
                    db,
                    "first.admin@example.com",
                    "another-very-long-password",
                )
    finally:
        app.dependency_overrides.clear()
        Base.metadata.drop_all(bind=engine)
        engine.dispose()



def test_progressive_account_lockout_persists_across_attempts_and_recovers(monkeypatch):
    from app import auth
    from app.config import settings

    client, engine = build_client()
    now = datetime.now(timezone.utc)
    clock = {"value": now}
    monkeypatch.setattr(auth, "utc_now", lambda: clock["value"])
    monkeypatch.setattr(settings, "app_env", "test")
    monkeypatch.setattr(settings, "require_email_verification", False)
    monkeypatch.setattr(settings, "smtp_host", None)

    email = "lockout-reader@example.com"
    password = "a-long-lockout-test-password"
    try:
        registered = client.post(
            "/api/auth/register",
            json={"email": email, "password": password},
        )
        assert registered.status_code == 201, registered.text

        for _ in range(5):
            failed = client.post(
                "/api/auth/login",
                json={"email": email, "password": "incorrect-password"},
            )
            assert failed.status_code == 401
            assert failed.json()["detail"] == "Invalid email or password"

        with sessionmaker(bind=engine, autoflush=False, autocommit=False)() as db:
            user = db.scalar(select(User).where(User.email == email))
            assert user is not None
            assert user.login_failed_attempts == 5
            first_lock = user.login_locked_until
            assert first_lock is not None
            if first_lock.tzinfo is None:
                first_lock = first_lock.replace(tzinfo=timezone.utc)
            assert first_lock == now + timedelta(minutes=5)

            lock_events = db.scalars(
                select(AuditEvent).where(AuditEvent.action == "auth.login_locked")
            ).all()
            assert len(lock_events) == 1
            assert lock_events[0].metadata_json["failed_attempt_count"] == 5
            assert lock_events[0].metadata_json["lockout_minutes"] == 5
            assert email not in str(lock_events[0].metadata_json)

        from app import auth
        real_verify_password = auth.verify_password
        lockout_verification_hashes = []

        def capture_locked_verification(raw_password: str, stored_hash: str) -> bool:
            lockout_verification_hashes.append(stored_hash)
            return real_verify_password(raw_password, stored_hash)

        monkeypatch.setattr(auth, "verify_password", capture_locked_verification)
        blocked_correct_password = client.post(
            "/api/auth/login",
            json={"email": email, "password": password},
        )
        assert blocked_correct_password.status_code == 401
        assert blocked_correct_password.json()["detail"] == "Invalid email or password"
        assert lockout_verification_hashes == [auth._DUMMY_PASSWORD_HASH]

        # Once the first lock expires, repeated failures advance to the next tier.
        clock["value"] = now + timedelta(minutes=6)
        for _ in range(5):
            failed = client.post(
                "/api/auth/login",
                json={"email": email, "password": "incorrect-password"},
            )
            assert failed.status_code == 401

        with sessionmaker(bind=engine, autoflush=False, autocommit=False)() as db:
            user = db.scalar(select(User).where(User.email == email))
            assert user is not None
            assert user.login_failed_attempts == 10
            second_lock = user.login_locked_until
            assert second_lock is not None
            if second_lock.tzinfo is None:
                second_lock = second_lock.replace(tzinfo=timezone.utc)
            assert second_lock == now + timedelta(minutes=21)

            lock_events = db.scalars(
                select(AuditEvent).where(AuditEvent.action == "auth.login_locked")
            ).all()
            assert sorted(event.metadata_json["lockout_minutes"] for event in lock_events) == [5, 15]

        still_locked = client.post(
            "/api/auth/login",
            json={"email": email, "password": password},
        )
        assert still_locked.status_code == 401

        clock["value"] = now + timedelta(minutes=22)
        recovered = client.post(
            "/api/auth/login",
            json={"email": email, "password": password},
        )
        assert recovered.status_code == 200, recovered.text
        assert recovered.json()["access_token"]

        with sessionmaker(bind=engine, autoflush=False, autocommit=False)() as db:
            user = db.scalar(select(User).where(User.email == email))
            assert user is not None
            assert user.login_failed_attempts == 0
            assert user.login_locked_until is None
            assert user.login_last_failed_at is None
    finally:
        app.dependency_overrides.clear()
        Base.metadata.drop_all(bind=engine)
        engine.dispose()



def test_unknown_login_uses_dummy_argon2_verification_to_reduce_account_timing_disclosure(monkeypatch):
    from app import auth

    client, engine = build_client()
    verified_hashes = []
    real_verify = auth.verify_password
    monkeypatch.setattr(auth.settings, "app_env", "test")

    def capture_verify(password: str, password_hash: str) -> bool:
        verified_hashes.append(password_hash)
        return real_verify(password, password_hash)

    monkeypatch.setattr(auth, "verify_password", capture_verify)
    try:
        registered = client.post(
            "/api/auth/register",
            json={
                "email": "known-timing-account@example.com",
                "password": "a-long-timing-test-password",
            },
        )
        assert registered.status_code == 201, registered.text

        with sessionmaker(bind=engine, autoflush=False, autocommit=False)() as db:
            user = db.scalar(select(User).where(User.email == "known-timing-account@example.com"))
            assert user is not None
            expected_real_hash = user.password_hash

        known = client.post(
            "/api/auth/login",
            json={
                "email": "known-timing-account@example.com",
                "password": "wrong-password",
            },
        )
        unknown = client.post(
            "/api/auth/login",
            json={
                "email": "missing-timing-account@example.com",
                "password": "wrong-password",
            },
        )
        assert known.status_code == unknown.status_code == 401
        assert known.json()["detail"] == unknown.json()["detail"] == "Invalid email or password"
        assert verified_hashes == [expected_real_hash, auth._DUMMY_PASSWORD_HASH]
        assert auth._DUMMY_PASSWORD_HASH != expected_real_hash
    finally:
        app.dependency_overrides.clear()
        Base.metadata.drop_all(bind=engine)
        engine.dispose()
