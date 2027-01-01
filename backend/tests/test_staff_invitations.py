import hashlib
from datetime import timedelta

from fastapi.testclient import TestClient
from sqlalchemy import select
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool
from sqlalchemy import create_engine

from app.database import get_db
from app.main import app
from app.models import Base, Role, StaffInvitation, User, UserRole, utc_now


INVITABLE_ROLES = (
    "reader",
    "reporter",
    "section_editor",
    "fact_checker",
    "legal_reviewer",
    "editor_in_chief",
    "super_admin",
)


def build_client():
    engine = create_engine(
        "sqlite://",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    SessionLocal = sessionmaker(bind=engine, autoflush=False, autocommit=False)
    Base.metadata.create_all(bind=engine)

    with SessionLocal() as db:
        for slug in INVITABLE_ROLES:
            db.add(
                Role(
                    slug=slug,
                    display_name=slug.replace("_", " ").title(),
                    description="Staff invitation test role",
                    is_system=True,
                    is_active=True,
                )
            )
        db.commit()

    def override_get_db():
        db = SessionLocal()
        try:
            yield db
        finally:
            db.close()

    app.dependency_overrides[get_db] = override_get_db
    return TestClient(app), engine, SessionLocal


def register_login(client: TestClient, email: str) -> tuple[str, str]:
    password = "a-very-long-invitation-test-password"
    registration = client.post(
        "/api/auth/register",
        json={"email": email, "password": password},
    )
    assert registration.status_code == 201, registration.text
    login = client.post(
        "/api/auth/login",
        json={"email": email, "password": password},
    )
    assert login.status_code == 200, login.text
    return login.json()["access_token"], registration.json()["id"]


def grant_super_admin(SessionLocal, user_id: str) -> None:
    with SessionLocal() as db:
        role = db.scalar(select(Role).where(Role.slug == "super_admin"))
        assert role is not None
        db.add(UserRole(user_id=user_id, role_id=role.id))
        db.commit()


def auth_headers(token: str) -> dict[str, str]:
    return {"Authorization": f"Bearer {token}"}


def invitation_token_from_email(messages: list[tuple[str, str, str]]) -> str:
    assert len(messages) == 1
    recipient, subject, body = messages[0]
    assert subject == "Invitation to join the newsroom"
    assert recipient
    marker = "/staff-invite?token="
    assert marker in body
    return body.split(marker, 1)[1].splitlines()[0].strip()


def test_staff_invitation_is_digest_only_single_use_and_assigns_normalized_role(monkeypatch):
    client, engine, SessionLocal = build_client()
    sent: list[tuple[str, str, str]] = []

    def fake_send_email(recipient, subject, body):
        sent.append((recipient, subject, body))

    monkeypatch.setattr("app.staff_invitations.send_email", fake_send_email)
    try:
        admin_token, admin_id = register_login(client, "invite-admin@example.com")
        grant_super_admin(SessionLocal, admin_id)

        created = client.post(
            "/api/admin/staff-invitations",
            headers=auth_headers(admin_token),
            json={
                "email": "New.Reporter@Example.com",
                "role_slug": "reporter",
                "expires_in_days": 7,
            },
        )
        assert created.status_code == 201, created.text
        invitation = created.json()
        assert invitation["email"] == "new.reporter@example.com"
        assert invitation["role_slug"] == "reporter"
        assert invitation["delivery_status"] == "sent"
        assert invitation["accepted_at"] is None
        assert "token" not in invitation
        assert "token_digest" not in invitation

        raw_token = invitation_token_from_email(sent)
        with SessionLocal() as db:
            stored = db.get(StaffInvitation, invitation["id"])
            assert stored is not None
            assert stored.token_digest == hashlib.sha256(raw_token.encode("utf-8")).hexdigest()
            assert stored.token_digest != raw_token

        accepted = client.post(
            "/api/auth/staff-invitations/accept",
            json={
                "token": raw_token,
                "password": "a-different-long-staff-invitation-password",
            },
        )
        assert accepted.status_code == 201, accepted.text
        assert accepted.json()["email"] == "new.reporter@example.com"
        assert accepted.json()["role"] == "reporter"
        assert accepted.json()["email_verified"] is True
        assert "password_hash" not in accepted.json()
        assert "access_token" not in accepted.json()

        with SessionLocal() as db:
            user = db.scalar(select(User).where(User.email == "new.reporter@example.com"))
            assert user is not None
            assert user.is_active is True
            assignment = db.scalar(
                select(UserRole).where(UserRole.user_id == user.id)
            )
            assert assignment is not None
            role = db.get(Role, assignment.role_id)
            assert role is not None and role.slug == "reporter"
            assert assignment.granted_by_user_id == admin_id
            stored = db.get(StaffInvitation, invitation["id"])
            assert stored is not None
            assert stored.accepted_at is not None
            assert stored.accepted_by_user_id == user.id

        replay = client.post(
            "/api/auth/staff-invitations/accept",
            json={
                "token": raw_token,
                "password": "a-different-long-staff-invitation-password",
            },
        )
        assert replay.status_code == 400
    finally:
        app.dependency_overrides.clear()
        Base.metadata.drop_all(bind=engine)
        engine.dispose()


def test_staff_invitation_rejects_super_admin_role_and_existing_accounts(monkeypatch):
    client, engine, SessionLocal = build_client()
    monkeypatch.setattr("app.staff_invitations.send_email", lambda *args: None)
    try:
        admin_token, admin_id = register_login(client, "invite-policy-admin@example.com")
        grant_super_admin(SessionLocal, admin_id)
        register_login(client, "existing-reader@example.com")

        forbidden_role = client.post(
            "/api/admin/staff-invitations",
            headers=auth_headers(admin_token),
            json={
                "email": "escalation@example.com",
                "role_slug": "super_admin",
                "expires_in_days": 7,
            },
        )
        assert forbidden_role.status_code == 422

        existing = client.post(
            "/api/admin/staff-invitations",
            headers=auth_headers(admin_token),
            json={
                "email": "EXISTING-READER@example.com",
                "role_slug": "reporter",
            },
        )
        assert existing.status_code == 409
        assert "RBAC" in existing.json()["detail"]

        listed = client.get("/api/admin/staff-invitations", headers=auth_headers(admin_token))
        assert listed.status_code == 200
        assert listed.json() == []
    finally:
        app.dependency_overrides.clear()
        Base.metadata.drop_all(bind=engine)
        engine.dispose()


def test_only_super_admin_can_list_create_or_revoke_staff_invitations(monkeypatch):
    client, engine, SessionLocal = build_client()
    sent: list[tuple[str, str, str]] = []
    monkeypatch.setattr("app.staff_invitations.send_email", lambda *args: sent.append(args))
    try:
        reader_token, _ = register_login(client, "invite-unauthorized-reader@example.com")
        admin_token, admin_id = register_login(client, "invite-revoke-admin@example.com")
        grant_super_admin(SessionLocal, admin_id)

        denied_list = client.get("/api/admin/staff-invitations", headers=auth_headers(reader_token))
        assert denied_list.status_code == 403
        denied_create = client.post(
            "/api/admin/staff-invitations",
            headers=auth_headers(reader_token),
            json={"email": "denied@example.com", "role_slug": "reporter"},
        )
        assert denied_create.status_code == 403

        created = client.post(
            "/api/admin/staff-invitations",
            headers=auth_headers(admin_token),
            json={"email": "revoke@example.com", "role_slug": "fact_checker"},
        )
        assert created.status_code == 201, created.text
        raw_token = invitation_token_from_email(sent)

        revoked = client.post(
            f"/api/admin/staff-invitations/{created.json()['id']}/revoke",
            headers=auth_headers(admin_token),
            json={"reason": "The newsroom no longer requires this temporary invitation."},
        )
        assert revoked.status_code == 200, revoked.text
        assert revoked.json()["revoked_at"] is not None

        accepted = client.post(
            "/api/auth/staff-invitations/accept",
            json={"token": raw_token, "password": "a-valid-long-invitation-password"},
        )
        assert accepted.status_code == 400
    finally:
        app.dependency_overrides.clear()
        Base.metadata.drop_all(bind=engine)
        engine.dispose()


def test_staff_invitation_email_delivery_state_is_explicit(monkeypatch):
    client, engine, SessionLocal = build_client()
    try:
        admin_token, admin_id = register_login(client, "invite-delivery-admin@example.com")
        grant_super_admin(SessionLocal, admin_id)

        def not_sent(*args):
            from app.email_service import EmailDeliveryError
            raise EmailDeliveryError("SMTP is not configured", outcome="not_sent")

        monkeypatch.setattr("app.staff_invitations.send_email", not_sent)
        failed = client.post(
            "/api/admin/staff-invitations",
            headers=auth_headers(admin_token),
            json={"email": "smtp-failed@example.com", "role_slug": "legal_reviewer"},
        )
        assert failed.status_code == 201, failed.text
        assert failed.json()["delivery_status"] == "failed"

        def uncertain(*args):
            from app.email_service import EmailDeliveryError
            raise EmailDeliveryError("SMTP result is uncertain", outcome="unknown")

        monkeypatch.setattr("app.staff_invitations.send_email", uncertain)
        unknown = client.post(
            "/api/admin/staff-invitations",
            headers=auth_headers(admin_token),
            json={"email": "smtp-unknown@example.com", "role_slug": "section_editor"},
        )
        assert unknown.status_code == 201, unknown.text
        assert unknown.json()["delivery_status"] == "unknown"
        assert unknown.json()["delivery_updated_at"] is not None
    finally:
        app.dependency_overrides.clear()
        Base.metadata.drop_all(bind=engine)
        engine.dispose()


def test_expired_invitation_cannot_be_accepted_and_new_invitation_supersedes_old(monkeypatch):
    client, engine, SessionLocal = build_client()
    sent: list[tuple[str, str, str]] = []
    monkeypatch.setattr("app.staff_invitations.send_email", lambda *args: sent.append(args))
    try:
        admin_token, admin_id = register_login(client, "invite-expiry-admin@example.com")
        grant_super_admin(SessionLocal, admin_id)

        first = client.post(
            "/api/admin/staff-invitations",
            headers=auth_headers(admin_token),
            json={"email": "superseded@example.com", "role_slug": "reporter"},
        )
        assert first.status_code == 201, first.text
        first_token = invitation_token_from_email(sent)

        second = client.post(
            "/api/admin/staff-invitations",
            headers=auth_headers(admin_token),
            json={"email": "superseded@example.com", "role_slug": "section_editor"},
        )
        assert second.status_code == 201, second.text
        second_token = sent[-1][2].split("/staff-invite?token=", 1)[1].splitlines()[0].strip()

        first_accept = client.post(
            "/api/auth/staff-invitations/accept",
            json={"token": first_token, "password": "a-valid-superseded-password"},
        )
        assert first_accept.status_code == 400

        with SessionLocal() as db:
            previous = db.get(StaffInvitation, first.json()["id"])
            assert previous is not None and previous.revoked_at is not None

        with SessionLocal() as db:
            current = db.get(StaffInvitation, second.json()["id"])
            assert current is not None
            current.expires_at = utc_now() - timedelta(seconds=1)
            db.commit()

        expired_accept = client.post(
            "/api/auth/staff-invitations/accept",
            json={"token": second_token, "password": "a-valid-expired-invitation-password"},
        )
        assert expired_accept.status_code == 400
        third = client.post(
            "/api/admin/staff-invitations",
            headers=auth_headers(admin_token),
            json={"email": "superseded@example.com", "role_slug": "legal_reviewer"},
        )
        assert third.status_code == 201, third.text
        with SessionLocal() as db:
            expired_previous = db.get(StaffInvitation, second.json()["id"])
            assert expired_previous is not None
            assert expired_previous.revoked_at is not None
            assert "Expired" in expired_previous.revoke_reason
    finally:
        app.dependency_overrides.clear()
        Base.metadata.drop_all(bind=engine)
        engine.dispose()


def test_database_rejects_two_open_invitations_for_the_same_email():
    client, engine, SessionLocal = build_client()
    try:
        now = utc_now()
        with SessionLocal() as db:
            role = db.scalar(select(Role).where(Role.slug == "reporter"))
            assert role is not None
            first = StaffInvitation(
                email="unique-open-invite@example.com",
                role_id=role.id,
                token_digest=hashlib.sha256(b"first-open-invite").hexdigest(),
                created_at=now,
                expires_at=now + timedelta(days=7),
                delivery_status="sent",
            )
            second = StaffInvitation(
                email="unique-open-invite@example.com",
                role_id=role.id,
                token_digest=hashlib.sha256(b"second-open-invite").hexdigest(),
                created_at=now,
                expires_at=now + timedelta(days=7),
                delivery_status="sent",
            )
            db.add(first)
            db.commit()
            db.add(second)
            try:
                db.commit()
                raise AssertionError("database accepted two simultaneously open invitations")
            except Exception as exc:
                from sqlalchemy.exc import IntegrityError
                assert isinstance(exc, IntegrityError)
                db.rollback()
    finally:
        app.dependency_overrides.clear()
        Base.metadata.drop_all(bind=engine)
        engine.dispose()
