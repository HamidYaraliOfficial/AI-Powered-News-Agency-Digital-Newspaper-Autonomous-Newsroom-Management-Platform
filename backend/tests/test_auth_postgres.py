"""PostgreSQL-only concurrency tests for authentication session state.

SQLite's in-memory test database does not implement SELECT ... FOR UPDATE.
These checks therefore run only when CI provides POSTGRES_TEST_URL.
"""

from concurrent.futures import ThreadPoolExecutor
from threading import Barrier
import os

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select
from sqlalchemy.orm import sessionmaker

from app.config import settings
from app.database import get_db
from app.main import app
from app.models import AuditEvent, Base, RefreshSession


POSTGRES_TEST_URL = os.getenv("POSTGRES_TEST_URL")


@pytest.mark.skipif(
    not POSTGRES_TEST_URL,
    reason="POSTGRES_TEST_URL is not configured in this environment",
)
def test_concurrent_refresh_replay_revokes_the_entire_session_family(monkeypatch):
    """Two simultaneous uses of one single-use refresh token must fail closed.

    The first request may rotate the token successfully. The second request,
    after obtaining the database row lock, must recognize the old token as
    replayed and revoke the replacement in the same family. This deliberately
    favors session-family revocation over accepting an ambiguous concurrent
    refresh result.
    """
    monkeypatch.setattr(settings, "app_env", "test")
    monkeypatch.setattr(settings, "require_email_verification", False)
    monkeypatch.setattr(settings, "smtp_host", None)

    engine = __import__("sqlalchemy").create_engine(
        POSTGRES_TEST_URL,
        pool_size=8,
        max_overflow=4,
        pool_pre_ping=True,
    )
    TestingSessionLocal = sessionmaker(bind=engine, autoflush=False, autocommit=False)

    # This test uses the dedicated CI database (not a developer or production DB).
    Base.metadata.drop_all(bind=engine)
    Base.metadata.create_all(bind=engine)

    def override_get_db():
        db = TestingSessionLocal()
        try:
            yield db
        finally:
            db.close()

    app.dependency_overrides[get_db] = override_get_db

    try:
        initial_client = TestClient(app)
        password = "postgres-concurrent-refresh-test-password"
        registered = initial_client.post(
            "/api/auth/register",
            json={"email": "concurrent-refresh@example.com", "password": password},
        )
        assert registered.status_code == 201, registered.text

        login = initial_client.post(
            "/api/auth/login",
            json={"email": "concurrent-refresh@example.com", "password": password},
        )
        assert login.status_code == 200, login.text

        original_refresh = initial_client.cookies.get("refresh_token")
        csrf_token = initial_client.cookies.get("csrf_token")
        assert original_refresh
        assert csrf_token

        # Separate clients model two browser contexts that both retained the
        # same refresh cookie before either request completed.
        clients = [TestClient(app), TestClient(app)]
        for client in clients:
            client.cookies.set("refresh_token", original_refresh, path="/api/auth")
            client.cookies.set("csrf_token", csrf_token, path="/")

        start = Barrier(2)

        def refresh(client: TestClient):
            start.wait(timeout=10)
            return client.post(
                "/api/auth/refresh",
                headers={"X-CSRF-Token": csrf_token},
            )

        with ThreadPoolExecutor(max_workers=2) as executor:
            futures = [executor.submit(refresh, client) for client in clients]
            responses = [future.result(timeout=30) for future in futures]

        assert sorted(response.status_code for response in responses) == [200, 401]
        replay_response = next(response for response in responses if response.status_code == 401)
        assert replay_response.json()["detail"] == "Refresh token reuse detected"

        with TestingSessionLocal() as db:
            sessions = db.scalars(
                select(RefreshSession).where(
                    RefreshSession.user_id
                    == db.scalar(
                        select(RefreshSession.user_id).where(
                            RefreshSession.token_hash
                            == __import__("hashlib").sha256(original_refresh.encode("utf-8")).hexdigest()
                        )
                    )
                )
            ).all()
            assert len(sessions) == 2
            assert all(session.revoked_at is not None for session in sessions)
            assert len({session.family_id for session in sessions}) == 1

            replay_events = db.scalars(
                select(AuditEvent).where(AuditEvent.action == "auth.refresh_reuse_detected")
            ).all()
            assert len(replay_events) == 1

        # The nominally successful response's access JWT is also rejected:
        # its newly rotated session was revoked when the replay was detected.
        successful_response = next(response for response in responses if response.status_code == 200)
        access_token = successful_response.json()["access_token"]
        profile = initial_client.get(
            "/api/auth/me",
            headers={"Authorization": f"Bearer {access_token}"},
        )
        assert profile.status_code == 401
    finally:
        app.dependency_overrides.clear()
        Base.metadata.drop_all(bind=engine)
        engine.dispose()
