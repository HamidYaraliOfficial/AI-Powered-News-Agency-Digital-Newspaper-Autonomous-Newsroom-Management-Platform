import pyotp
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, select
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app.config import settings
from app.database import get_db
from app.main import app
from app.models import Base, MfaLoginChallenge, MfaRecoveryCode, User
from app.mfa_service import verify_totp_counter


def fake_step_counter(sequence):
    def verify(secret, code, *, last_counter=None, now=None, window=1):
        if not code.isdigit() or len(code) != 6:
            return None
        next_counter = max(sequence[0] + 1, (last_counter if last_counter is not None else -1) + 1)
        sequence[0] = next_counter
        return next_counter
    return verify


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


def register_and_login(client, email="mfa@example.com"):
    password = "a-very-long-mfa-password"
    registered = client.post(
        "/api/auth/register",
        json={"email": email, "password": password},
    )
    assert registered.status_code == 201
    logged_in = client.post(
        "/api/auth/login",
        json={"email": email, "password": password},
    )
    assert logged_in.status_code == 200
    headers = {"Authorization": f"Bearer {logged_in.json()['access_token']}"}
    return password, headers


def start_and_enable_mfa(client, password, headers):
    started = client.post(
        "/api/auth/mfa/setup",
        headers=headers,
        json={"password": password},
    )
    assert started.status_code == 200
    setup = started.json()
    assert "secret=" in setup["provisioning_uri"]
    assert setup["expires_in"] == 600

    code = pyotp.TOTP(setup["secret"]).now()
    enabled = client.post(
        "/api/auth/mfa/enable",
        headers=headers,
        json={"password": password, "code": code},
    )
    assert enabled.status_code == 200
    assert len(enabled.json()["recovery_codes"]) == 10
    return setup["secret"], enabled.json()["recovery_codes"]


def test_totp_enrollment_mfa_login_and_single_use_recovery_code(monkeypatch):
    client, engine, session_factory = setup_client()
    monkeypatch.setattr(
        settings,
        "mfa_encryption_key",
        "MDAwMDAwMDAwMDAwMDAwMDAwMDAwMDAwMDAwMDAwMDA=",
    )
    monkeypatch.setattr("app.auth.verify_totp_counter", fake_step_counter([0]))
    try:
        password, headers = register_and_login(client)
        secret, recovery_codes = start_and_enable_mfa(client, password, headers)

        status_response = client.get("/api/auth/mfa/status", headers=headers)
        assert status_response.status_code == 200
        assert status_response.json() == {"enabled": True, "remaining_recovery_codes": 10}

        with session_factory() as db:
            user = db.scalar(select(User).where(User.email == "mfa@example.com"))
            assert user is not None
            assert user.mfa_enabled is True
            assert user.mfa_secret_ciphertext != secret
            assert user.mfa_pending_secret_ciphertext is None
            codes = db.scalars(
                select(MfaRecoveryCode).where(MfaRecoveryCode.user_id == user.id)
            ).all()
            assert len(codes) == 10
            assert all(code.token_digest not in recovery_codes for code in codes)

        password_login = client.post(
            "/api/auth/login",
            json={"email": "mfa@example.com", "password": password},
        )
        assert password_login.status_code == 200
        challenge = password_login.json()
        assert challenge["mfa_required"] is True
        assert "access_token" not in challenge
        assert challenge["expires_in"] == 300

        mfa_login = client.post(
            "/api/auth/login/mfa",
            json={
                "challenge_token": challenge["challenge_token"],
                "code": pyotp.TOTP(secret).now(),
            },
        )
        assert mfa_login.status_code == 200
        assert "access_token" in mfa_login.json()
        access_headers = {"Authorization": f"Bearer {mfa_login.json()['access_token']}"}
        assert client.get("/api/auth/me", headers=access_headers).status_code == 200

        replay = client.post(
            "/api/auth/login/mfa",
            json={
                "challenge_token": challenge["challenge_token"],
                "code": pyotp.TOTP(secret).now(),
            },
        )
        assert replay.status_code == 401

        recovery_challenge = client.post(
            "/api/auth/login",
            json={"email": "mfa@example.com", "password": password},
        )
        recovery_login = client.post(
            "/api/auth/login/mfa",
            json={
                "challenge_token": recovery_challenge.json()["challenge_token"],
                "code": recovery_codes[0],
            },
        )
        assert recovery_login.status_code == 200

        used_recovery_challenge = client.post(
            "/api/auth/login",
            json={"email": "mfa@example.com", "password": password},
        )
        reused_recovery = client.post(
            "/api/auth/login/mfa",
            json={
                "challenge_token": used_recovery_challenge.json()["challenge_token"],
                "code": recovery_codes[0],
            },
        )
        assert reused_recovery.status_code == 401

        status_after_recovery = client.get("/api/auth/mfa/status", headers=access_headers)
        assert status_after_recovery.json()["remaining_recovery_codes"] == 9
    finally:
        app.dependency_overrides.clear()
        Base.metadata.drop_all(bind=engine)
        engine.dispose()


def test_mfa_disable_requires_password_and_valid_totp_and_revokes_sessions(monkeypatch):
    client, engine, session_factory = setup_client()
    monkeypatch.setattr(
        settings,
        "mfa_encryption_key",
        "MDAwMDAwMDAwMDAwMDAwMDAwMDAwMDAwMDAwMDAwMDA=",
    )
    monkeypatch.setattr("app.auth.verify_totp_counter", fake_step_counter([0]))
    try:
        password, headers = register_and_login(client, "mfa-disable@example.com")
        secret, _ = start_and_enable_mfa(client, password, headers)

        denied = client.post(
            "/api/auth/mfa/disable",
            headers=headers,
            json={"password": "wrong-password", "code": pyotp.TOTP(secret).now()},
        )
        assert denied.status_code == 401

        disabled = client.post(
            "/api/auth/mfa/disable",
            headers=headers,
            json={"password": password, "code": pyotp.TOTP(secret).now()},
        )
        assert disabled.status_code == 200
        assert disabled.json()["message"].startswith("MFA disabled")
        assert client.get("/api/auth/me", headers=headers).status_code == 401

        login_again = client.post(
            "/api/auth/login",
            json={"email": "mfa-disable@example.com", "password": password},
        )
        assert login_again.status_code == 200
        assert "access_token" in login_again.json()

        with session_factory() as db:
            user = db.scalar(select(User).where(User.email == "mfa-disable@example.com"))
            assert user is not None
            assert user.mfa_enabled is False
            assert user.mfa_secret_ciphertext is None
            assert db.scalars(
                select(MfaRecoveryCode).where(MfaRecoveryCode.user_id == user.id)
            ).all() == []
    finally:
        app.dependency_overrides.clear()
        Base.metadata.drop_all(bind=engine)
        engine.dispose()


def test_mfa_challenge_locks_after_five_invalid_codes(monkeypatch):
    client, engine, session_factory = setup_client()
    monkeypatch.setattr(
        settings,
        "mfa_encryption_key",
        "MDAwMDAwMDAwMDAwMDAwMDAwMDAwMDAwMDAwMDAwMDA=",
    )
    try:
        password, headers = register_and_login(client, "mfa-lockout@example.com")
        secret, _ = start_and_enable_mfa(client, password, headers)
        challenge = client.post(
            "/api/auth/login",
            json={"email": "mfa-lockout@example.com", "password": password},
        ).json()

        for attempt in range(5):
            response = client.post(
                "/api/auth/login/mfa",
                json={
                    "challenge_token": challenge["challenge_token"],
                    "code": "000000" if pyotp.TOTP(secret).now() != "000000" else "999999",
                },
            )
            assert response.status_code == 401

        with session_factory() as db:
            record = db.scalar(
                select(MfaLoginChallenge).where(
                    MfaLoginChallenge.id
                    == __import__("jwt").decode(
                        challenge["challenge_token"],
                        settings.jwt_secret_key,
                        algorithms=["HS256"],
                        audience=settings.jwt_audience,
                        issuer=settings.jwt_issuer,
                    )["jti"]
                )
            )
            assert record is not None
            assert record.failed_attempts == 5
            assert record.consumed_at is not None
    finally:
        app.dependency_overrides.clear()
        Base.metadata.drop_all(bind=engine)
        engine.dispose()



def test_totp_counter_rejects_reuse_of_same_time_step():
    from datetime import datetime, timezone

    secret = pyotp.random_base32()
    fixed_time = datetime(2026, 12, 31, 12, 0, 0, tzinfo=timezone.utc)
    totp = pyotp.TOTP(secret)
    code = totp.at(fixed_time)
    accepted = verify_totp_counter(secret, code, now=fixed_time)
    assert accepted is not None
    assert verify_totp_counter(secret, code, last_counter=accepted, now=fixed_time) is None
