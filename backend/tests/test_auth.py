from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app.database import get_db
from app.main import app
from app.models import Base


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
            json={"email": "editor@example.test", "password": "a-very-long-test-password"},
        )
        assert registered.status_code == 201
        assert registered.json()["role"] == "reader"
        assert "password_hash" not in registered.json()

        duplicate = client.post(
            "/api/auth/register",
            json={"email": "EDITOR@example.test", "password": "a-very-long-test-password"},
        )
        assert duplicate.status_code == 409

        login = client.post(
            "/api/auth/login",
            json={"email": "editor@example.test", "password": "a-very-long-test-password"},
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
        assert profile.json()["email"] == "editor@example.test"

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
            json={"email": "reader@example.test", "password": "a-very-long-test-password"},
        )
        invalid = client.post(
            "/api/auth/login",
            json={"email": "reader@example.test", "password": "incorrect-password"},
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
            json={"email": "csrf@example.test", "password": "a-very-long-test-password"},
        )
        login = client.post(
            "/api/auth/login",
            json={"email": "csrf@example.test", "password": "a-very-long-test-password"},
        )
        assert login.status_code == 200
        response = client.post("/api/auth/refresh")
        assert response.status_code == 403
    finally:
        app.dependency_overrides.clear()
        Base.metadata.drop_all(bind=engine)
        engine.dispose()
