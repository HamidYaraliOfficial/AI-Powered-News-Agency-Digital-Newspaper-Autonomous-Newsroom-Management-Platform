"""PostgreSQL row-lock and partial-index tests for staff invitations."""

import hashlib
import os
from concurrent.futures import ThreadPoolExecutor
from threading import Barrier, Event

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, func, select
from sqlalchemy.orm import sessionmaker

from app.config import settings
from app.database import get_db
from app.main import app
from app.models import Base, Role, StaffInvitation, User, UserRole


POSTGRES_TEST_URL = os.getenv("POSTGRES_TEST_URL")


@pytest.mark.skipif(
    not POSTGRES_TEST_URL,
    reason="POSTGRES_TEST_URL is not configured in this environment",
)
def test_concurrent_staff_invitation_creation_and_acceptance_is_single_use(monkeypatch):
    monkeypatch.setattr(settings, "app_env", "test")
    monkeypatch.setattr(settings, "require_email_verification", False)
    monkeypatch.setattr(settings, "smtp_host", None)

    engine = create_engine(
        POSTGRES_TEST_URL,
        pool_size=12,
        max_overflow=4,
        pool_pre_ping=True,
    )
    SessionLocal = sessionmaker(bind=engine, autoflush=False, autocommit=False)
    Base.metadata.drop_all(bind=engine)
    Base.metadata.create_all(bind=engine)

    def override_get_db():
        db = SessionLocal()
        try:
            yield db
        finally:
            db.close()

    app.dependency_overrides[get_db] = override_get_db
    sent_messages: list[tuple[str, str, str]] = []
    smtp_started = Event()
    release_smtp = Event()

    def fake_send_email(recipient: str, subject: str, body: str) -> None:
        sent_messages.append((recipient, subject, body))
        smtp_started.set()
        if not release_smtp.wait(timeout=20):
            raise TimeoutError("test SMTP gate was not released")

    monkeypatch.setattr("app.staff_invitations.send_email", fake_send_email)

    try:
        with SessionLocal() as db:
            for slug in ("reader", "super_admin", "reporter"):
                db.add(
                    Role(
                        slug=slug,
                        display_name=slug.replace("_", " ").title(),
                        description="PostgreSQL invitation concurrency test role",
                        is_system=True,
                        is_active=True,
                    )
                )
            db.commit()

        admin_client = TestClient(app)
        password = "postgres-staff-invitation-admin-password"
        registered = admin_client.post(
            "/api/auth/register",
            json={"email": "postgres-invitation-admin@example.com", "password": password},
        )
        assert registered.status_code == 201, registered.text
        login = admin_client.post(
            "/api/auth/login",
            json={"email": "postgres-invitation-admin@example.com", "password": password},
        )
        assert login.status_code == 200, login.text
        admin_token = login.json()["access_token"]
        admin_id = registered.json()["id"]

        with SessionLocal() as db:
            super_admin = db.scalar(select(Role).where(Role.slug == "super_admin"))
            assert super_admin is not None
            db.add(UserRole(user_id=admin_id, role_id=super_admin.id))
            db.commit()

        headers = {"Authorization": f"Bearer {admin_token}"}
        clients = [TestClient(app), TestClient(app)]

        def create_invite(client: TestClient):
            return client.post(
                "/api/admin/staff-invitations",
                headers=headers,
                json={
                    "email": "concurrent-staff@example.com",
                    "role_slug": "reporter",
                    "expires_in_days": 7,
                },
            )

        # Hold the first SMTP call after the invitation is committed but before
        # delivery certainty is recorded. A second request must not revoke it
        # and emit a now-invalid link while submission is still in flight.
        with ThreadPoolExecutor(max_workers=2) as executor:
            first_future = executor.submit(create_invite, clients[0])
            assert smtp_started.wait(timeout=10)
            second_response = create_invite(clients[1])
            release_smtp.set()
            first_response = first_future.result(timeout=45)

        create_responses = [first_response, second_response]
        assert sorted(response.status_code for response in create_responses) == [201, 409]
        successful_create = next(response for response in create_responses if response.status_code == 201)
        assert successful_create.json()["delivery_status"] == "sent"
        assert len(sent_messages) == 1

        token_marker = "/staff-invite?token="
        sent_tokens = []
        for recipient, subject, body in sent_messages:
            assert recipient == "concurrent-staff@example.com"
            assert subject == "Invitation to join the newsroom"
            assert token_marker in body
            raw = body.split(token_marker, 1)[1].splitlines()[0].strip()
            sent_tokens.append(raw)

        with SessionLocal() as db:
            open_invitations = db.scalars(
                select(StaffInvitation).where(
                    StaffInvitation.email == "concurrent-staff@example.com",
                    StaffInvitation.accepted_at.is_(None),
                    StaffInvitation.revoked_at.is_(None),
                )
            ).all()
            assert len(open_invitations) == 1
            token_digest = open_invitations[0].token_digest
            matching_tokens = [
                token for token in sent_tokens
                if hashlib.sha256(token.encode("utf-8")).hexdigest() == token_digest
            ]
            assert len(matching_tokens) == 1
            raw_token = matching_tokens[0]
            assert token_digest != raw_token

        accept_barrier = Barrier(2)
        acceptance_clients = [TestClient(app), TestClient(app)]

        def accept_invite(client: TestClient):
            accept_barrier.wait(timeout=10)
            return client.post(
                "/api/auth/staff-invitations/accept",
                json={
                    "token": raw_token,
                    "password": "postgres-accepted-staff-account-password",
                },
            )

        with ThreadPoolExecutor(max_workers=2) as executor:
            futures = [executor.submit(accept_invite, client) for client in acceptance_clients]
            accept_responses = [future.result(timeout=45) for future in futures]

        assert sorted(response.status_code for response in accept_responses) == [201, 400]
        accepted = next(response for response in accept_responses if response.status_code == 201)
        assert accepted.json()["email"] == "concurrent-staff@example.com"
        assert accepted.json()["role"] == "reporter"
        assert "password_hash" not in accepted.json()

        with SessionLocal() as db:
            invited_users = db.scalars(
                select(User).where(User.email == "concurrent-staff@example.com")
            ).all()
            assert len(invited_users) == 1
            invitation = db.scalar(
                select(StaffInvitation).where(StaffInvitation.token_digest == token_digest)
            )
            assert invitation is not None
            assert invitation.accepted_at is not None
            assert invitation.accepted_by_user_id == invited_users[0].id
            assert db.scalar(
                select(func.count(UserRole.id)).where(
                    UserRole.user_id == invited_users[0].id
                )
            ) == 1
    finally:
        app.dependency_overrides.clear()
        Base.metadata.drop_all(bind=engine)
        engine.dispose()
