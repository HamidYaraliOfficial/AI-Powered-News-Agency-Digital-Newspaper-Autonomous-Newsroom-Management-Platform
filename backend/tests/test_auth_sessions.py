from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app.database import get_db
from app.main import app
from app.models import Base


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
    return TestClient(app), engine


def test_user_can_list_revoke_one_and_revoke_all_sessions():
    client, engine = setup_client()
    try:
        registration = client.post(
            "/api/auth/register",
            json={"email": "sessions@example.com", "password": "a-very-long-session-password"},
        )
        assert registration.status_code == 201

        login_one = client.post(
            "/api/auth/login",
            json={"email": "sessions@example.com", "password": "a-very-long-session-password"},
        )
        login_two = client.post(
            "/api/auth/login",
            json={"email": "sessions@example.com", "password": "a-very-long-session-password"},
        )
        assert login_one.status_code == 200
        assert login_two.status_code == 200

        token_one = login_one.json()["access_token"]
        token_two = login_two.json()["access_token"]
        headers_one = {"Authorization": f"Bearer {token_one}"}
        headers_two = {"Authorization": f"Bearer {token_two}"}

        sessions = client.get("/api/auth/sessions", headers=headers_two)
        assert sessions.status_code == 200
        assert len(sessions.json()) == 2
        current = next(item for item in sessions.json() if item["is_current"])
        other = next(item for item in sessions.json() if not item["is_current"])

        revoked = client.delete(
            f"/api/auth/sessions/{other['id']}",
            headers=headers_two,
        )
        assert revoked.status_code == 204
        stale_profile = client.get("/api/auth/me", headers=headers_one)
        assert stale_profile.status_code == 401

        still_active = client.get("/api/auth/sessions", headers=headers_two)
        assert still_active.status_code == 200
        other_after = next(item for item in still_active.json() if item["id"] == other["id"])
        assert other_after["revoked_at"] is not None

        all_revoked = client.post("/api/auth/sessions/revoke-all", headers=headers_two)
        assert all_revoked.status_code == 204
        current_profile = client.get("/api/auth/me", headers=headers_two)
        assert current_profile.status_code == 401
    finally:
        app.dependency_overrides.clear()
        Base.metadata.drop_all(bind=engine)
        engine.dispose()


def test_user_cannot_revoke_another_users_session():
    client, engine = setup_client()
    try:
        users = []
        for email in ["owner@example.com", "intruder@example.com"]:
            password = "a-very-long-shared-password"
            client.post("/api/auth/register", json={"email": email, "password": password})
            login = client.post("/api/auth/login", json={"email": email, "password": password})
            users.append(login.json()["access_token"])

        owner_headers = {"Authorization": f"Bearer {users[0]}"}
        intruder_headers = {"Authorization": f"Bearer {users[1]}"}
        sessions = client.get("/api/auth/sessions", headers=owner_headers)
        session_id = sessions.json()[0]["id"]

        response = client.delete(
            f"/api/auth/sessions/{session_id}",
            headers=intruder_headers,
        )
        assert response.status_code == 404
        assert client.get("/api/auth/me", headers=owner_headers).status_code == 200
    finally:
        app.dependency_overrides.clear()
        Base.metadata.drop_all(bind=engine)
        engine.dispose()
