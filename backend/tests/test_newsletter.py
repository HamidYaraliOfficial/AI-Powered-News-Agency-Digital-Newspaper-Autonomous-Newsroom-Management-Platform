import re
from datetime import timedelta

from cryptography.fernet import Fernet
from fastapi.testclient import TestClient
from sqlalchemy import select
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool
from sqlalchemy import create_engine

from app.config import settings
from app.database import get_db
from app.email_service import EmailDeliveryError
from app.main import app
from app.models import AuditEvent, Base, NewsletterSubscription, utc_now
from app.newsletter import _email_digest


def setup_client():
    engine = create_engine(
        "sqlite://",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    factory = sessionmaker(bind=engine, autoflush=False, autocommit=False)
    Base.metadata.create_all(bind=engine)

    def override_get_db():
        db = factory()
        try:
            yield db
        finally:
            db.close()

    app.dependency_overrides[get_db] = override_get_db
    return TestClient(app), engine, factory


def configure_newsletter(monkeypatch, *, smtp=True):
    key = Fernet.generate_key().decode("ascii")
    monkeypatch.setattr(settings, "newsletter_pii_encryption_key", key)
    monkeypatch.setattr(settings, "smtp_host", "smtp.example.com" if smtp else None)
    monkeypatch.setattr(settings, "smtp_from_email", "news@example.com" if smtp else None)
    monkeypatch.setattr(settings, "public_app_url", "https://news.example.com")
    sent = []

    def fake_send_email(recipient, subject, body):
        sent.append((recipient, subject, body))

    monkeypatch.setattr("app.newsletter.send_email", fake_send_email)
    return key, sent


def token_from_email(body, route):
    match = re.search(r"https://news\.example\.com/newsletter/" + route + r"\?token=([A-Za-z0-9_-]+)", body)
    assert match is not None, body
    return match.group(1)


def subscribe(client, email="reader@example.com"):
    return client.post(
        "/api/newsletter/subscribe",
        json={"email": email, "consent": True},
    )


def test_newsletter_double_opt_in_encrypts_email_and_unsubscribe_is_one_time(monkeypatch):
    client, engine, factory = setup_client()
    key, sent = configure_newsletter(monkeypatch)
    try:
        response = subscribe(client)
        assert response.status_code == 202
        assert response.json()["message"].startswith("If the address")

        assert len(sent) == 1
        recipient, subject, body = sent[0]
        assert recipient == "reader@example.com"
        verify_token = token_from_email(body, "confirm")
        unsubscribe_token = token_from_email(body, "unsubscribe")

        with factory() as db:
            subscription = db.scalar(
                select(NewsletterSubscription).where(
                    NewsletterSubscription.email_digest == _email_digest("reader@example.com")
                )
            )
            assert subscription is not None
            assert subscription.status == "pending"
            assert subscription.verification_token_digest is not None
            assert subscription.verification_token_digest != verify_token
            assert subscription.unsubscribe_token_digest != unsubscribe_token
            assert subscription.email_digest == _email_digest("reader@example.com")
            assert "reader@example.com" not in subscription.email_ciphertext
            plaintext = __import__("cryptography.fernet", fromlist=["Fernet"]).Fernet(key.encode()).decrypt(
                subscription.email_ciphertext.encode()
            ).decode()
            assert plaintext == "reader@example.com"
            events = db.scalars(
                select(AuditEvent).where(AuditEvent.action == "newsletter.subscription_requested")
            ).all()
            assert len(events) == 1
            assert "reader@example.com" not in str(events[0].metadata_json)

        confirmed = client.post(
            "/api/newsletter/confirm",
            json={"token": verify_token},
        )
        assert confirmed.status_code == 200
        assert confirmed.json()["message"] == "Your newsletter subscription is confirmed."

        replay = client.post("/api/newsletter/confirm", json={"token": verify_token})
        assert replay.status_code == 400

        with factory() as db:
            subscription = db.scalar(
                select(NewsletterSubscription).where(
                    NewsletterSubscription.email_digest == _email_digest("reader@example.com")
                )
            )
            assert subscription is not None
            assert subscription.status == "active"
            assert subscription.verification_token_digest is None
            assert subscription.confirmed_at is not None

        unsubscribed = client.post(
            "/api/newsletter/unsubscribe",
            json={"token": unsubscribe_token},
        )
        assert unsubscribed.status_code == 200
        assert unsubscribed.json()["message"] == "Your newsletter subscription has been cancelled."
        replay_unsubscribe = client.post(
            "/api/newsletter/unsubscribe",
            json={"token": unsubscribe_token},
        )
        assert replay_unsubscribe.status_code == 200
        assert "If the link was valid" in replay_unsubscribe.json()["message"]

        with factory() as db:
            subscription = db.scalar(
                select(NewsletterSubscription).where(
                    NewsletterSubscription.email_digest == _email_digest("reader@example.com")
                )
            )
            assert subscription is not None
            assert subscription.status == "unsubscribed"
            assert subscription.unsubscribe_token_digest is None
            assert subscription.unsubscribed_at is not None
    finally:
        app.dependency_overrides.clear()
        Base.metadata.drop_all(bind=engine)
        engine.dispose()


def test_newsletter_requires_explicit_consent_and_smtp(monkeypatch):
    client, engine, factory = setup_client()
    configure_newsletter(monkeypatch)
    try:
        no_consent = client.post(
            "/api/newsletter/subscribe",
            json={"email": "no-consent@example.com", "consent": False},
        )
        assert no_consent.status_code == 422

        configure_newsletter(monkeypatch, smtp=False)
        unavailable = subscribe(client, "smtp-missing@example.com")
        assert unavailable.status_code == 503
        with factory() as db:
            assert db.scalars(select(NewsletterSubscription)).all() == []
    finally:
        app.dependency_overrides.clear()
        Base.metadata.drop_all(bind=engine)
        engine.dispose()


def test_newsletter_email_failure_clears_bearer_tokens_without_activation(monkeypatch):
    client, engine, factory = setup_client()
    configure_newsletter(monkeypatch)

    def failing_send(*args, **kwargs):
        raise EmailDeliveryError("SMTP error")

    monkeypatch.setattr("app.newsletter.send_email", failing_send)
    try:
        response = subscribe(client, "mail-failure@example.com")
        assert response.status_code == 202
        with factory() as db:
            subscription = db.scalar(select(NewsletterSubscription))
            assert subscription is not None
            assert subscription.status == "pending"
            assert subscription.verification_token_digest is None
            assert subscription.verification_expires_at is None
            assert subscription.unsubscribe_token_digest is None
            failure = db.scalar(
                select(AuditEvent).where(
                    AuditEvent.action == "newsletter.confirmation_delivery_failed"
                )
            )
            assert failure is not None
            assert "mail-failure@example.com" not in str(failure.metadata_json)
    finally:
        app.dependency_overrides.clear()
        Base.metadata.drop_all(bind=engine)
        engine.dispose()


def test_newsletter_confirmation_token_expiry_and_unsubscribe_before_confirmation(monkeypatch):
    client, engine, factory = setup_client()
    _, sent = configure_newsletter(monkeypatch)
    try:
        assert subscribe(client, "expired@example.com").status_code == 202
        verification = token_from_email(sent[0][2], "confirm")
        unsubscribe = token_from_email(sent[0][2], "unsubscribe")
        with factory() as db:
            subscription = db.scalar(select(NewsletterSubscription))
            assert subscription is not None
            subscription.verification_expires_at = utc_now() - timedelta(seconds=1)
            db.commit()

        expired = client.post("/api/newsletter/confirm", json={"token": verification})
        assert expired.status_code == 400

        cancelled = client.post("/api/newsletter/unsubscribe", json={"token": unsubscribe})
        assert cancelled.status_code == 200
        with factory() as db:
            subscription = db.scalar(select(NewsletterSubscription))
            assert subscription is not None
            assert subscription.status == "unsubscribed"
            assert subscription.confirmed_at is None
    finally:
        app.dependency_overrides.clear()
        Base.metadata.drop_all(bind=engine)
        engine.dispose()


def test_unsubscribed_newsletter_address_can_resubscribe_with_fresh_tokens(monkeypatch):
    client, engine, factory = setup_client()
    _, sent = configure_newsletter(monkeypatch)
    try:
        assert subscribe(client, "resubscribe@example.com").status_code == 202
        old_unsubscribe_token = token_from_email(sent[0][2], "unsubscribe")
        assert client.post(
            "/api/newsletter/unsubscribe",
            json={"token": old_unsubscribe_token},
        ).status_code == 200

        assert subscribe(client, "resubscribe@example.com").status_code == 202
        assert len(sent) == 2
        new_verification = token_from_email(sent[1][2], "confirm")
        assert new_verification != token_from_email(sent[0][2], "confirm")
        assert client.post(
            "/api/newsletter/confirm",
            json={"token": new_verification},
        ).status_code == 200
        with factory() as db:
            subscription = db.scalar(select(NewsletterSubscription))
            assert subscription is not None
            assert subscription.status == "active"
    finally:
        app.dependency_overrides.clear()
        Base.metadata.drop_all(bind=engine)
        engine.dispose()


def test_newsletter_subscribe_does_not_enumerate_existing_active_address(monkeypatch):
    client, engine, factory = setup_client()
    _, sent = configure_newsletter(monkeypatch)
    try:
        subscribe(client, "existing@example.com")
        token = token_from_email(sent[0][2], "confirm")
        assert client.post("/api/newsletter/confirm", json={"token": token}).status_code == 200
        sent.clear()

        existing = subscribe(client, "existing@example.com")
        unknown = subscribe(client, "not-existing@example.com")
        assert existing.status_code == unknown.status_code == 202
        assert existing.json() == unknown.json()
        # The known active address receives no new email; the unknown address gets
        # its opt-in message, while the public HTTP response remains indistinguishable.
        assert len(sent) == 1
        assert sent[0][0] == "not-existing@example.com"
    finally:
        app.dependency_overrides.clear()
        Base.metadata.drop_all(bind=engine)
        engine.dispose()
