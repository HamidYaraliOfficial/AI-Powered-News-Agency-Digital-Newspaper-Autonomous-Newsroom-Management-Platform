from datetime import datetime, timedelta, timezone

from cryptography.fernet import Fernet
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, select, func
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app.config import settings
from app.database import get_db
from app.main import app
from app.models import (
    Base, NewsletterCampaign, NewsletterCampaignDelivery, NewsletterSubscription,
    NewsArticle, NewsVersion, Permission, Role, RolePermission, User,
)
from app.newsletter import _email_digest, _encrypt_email, _token_digest
from app.newsletter_worker import run_once


def setup_client():
    engine = create_engine("sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool)
    factory = sessionmaker(bind=engine, autoflush=False, autocommit=False, expire_on_commit=False)
    Base.metadata.create_all(bind=engine)

    def override_get_db():
        db = factory()
        try:
            yield db
        finally:
            db.close()

    app.dependency_overrides[get_db] = override_get_db
    return TestClient(app), engine, factory


def create_user(client, factory, email, role):
    password = "a-long-campaign-test-password"
    response = client.post("/api/auth/register", json={"email": email, "password": password})
    assert response.status_code == 201, response.text
    with factory() as db:
        user = db.scalar(select(User).where(User.email == email))
        user.role = role
        role_row = db.scalar(select(Role).where(Role.slug == role))
        if role_row is None:
            role_row = Role(slug=role, display_name=role, description="Campaign test role", is_system=True, is_active=True)
            db.add(role_row)
            db.flush()
        if role in {"editor_in_chief", "super_admin"}:
            permission = db.scalar(select(Permission).where(Permission.slug == "newsletter.manage"))
            if permission is None:
                permission = Permission(
                    slug="newsletter.manage", resource="newsletter", action="manage",
                    description="Manage email campaigns",
                )
                db.add(permission)
                db.flush()
            if db.get(RolePermission, (role_row.id, permission.id)) is None:
                db.add(RolePermission(role_id=role_row.id, permission_id=permission.id))
        user_id = user.id
        db.commit()
    login = client.post("/api/auth/login", json={"email": email, "password": password})
    assert login.status_code == 200, login.text
    return user_id, {"Authorization": "Bearer " + login.json()["access_token"]}


def seed_published_story(factory, author_id, slug="campaign-story"):
    with factory() as db:
        article = NewsArticle(
            slug=slug, title="Selected published article", subtitle=None,
            summary="The public summary is included in selected story campaigns.",
            body="The current published version body for a newsletter story.",
            category_id=None, author_user_id=author_id, status="published",
            current_version_number=1, published_version_number=1,
            published_at=datetime.now(timezone.utc),
        )
        db.add(article)
        db.flush()
        version = NewsVersion(
            article_id=article.id, version_number=1, title=article.title,
            subtitle=None, summary=article.summary, body=article.body,
            content_type="news", edit_note="newsletter campaign test",
            created_by_user_id=author_id,
        )
        db.add(version)
        db.commit()
        return article.id


def test_campaign_authorization_selection_schedule_and_cancel():
    client, engine, factory = setup_client()
    try:
        user_id, editor = create_user(client, factory, "newsletter-editor@example.com", "editor_in_chief")
        _, reader = create_user(client, factory, "newsletter-reader@example.com", "reader")
        seed_published_story(factory, user_id)

        denied = client.get("/api/newsletter/campaigns", headers=reader)
        assert denied.status_code == 403

        invalid = client.post("/api/newsletter/campaigns", headers=editor, json={
            "name": "Bad campaign", "subject": "Stories", "introduction": "Today",
            "campaign_type": "selected_stories", "article_slugs": ["private-or-missing"],
        })
        assert invalid.status_code == 422

        created = client.post("/api/newsletter/campaigns", headers=editor, json={
            "name": "Selected stories", "subject": "Your daily reading",
            "introduction": "Here are the editor-selected stories.",
            "campaign_type": "selected_stories", "article_slugs": ["campaign-story"],
            "cadence": "once",
        })
        assert created.status_code == 201, created.text
        campaign_id = created.json()["id"]
        assert created.json()["status"] == "draft"
        assert created.json()["article_slugs"] == ["campaign-story"]

        scheduled = client.post(
            f"/api/newsletter/campaigns/{campaign_id}/schedule",
            headers=editor,
            json={"scheduled_at": (datetime.now(timezone.utc) + timedelta(hours=2)).isoformat()},
        )
        assert scheduled.status_code == 200, scheduled.text
        assert scheduled.json()["status"] == "scheduled"

        cancelled = client.post(f"/api/newsletter/campaigns/{campaign_id}/cancel", headers=editor)
        assert cancelled.status_code == 200, cancelled.text
        assert cancelled.json()["status"] == "cancelled"
    finally:
        app.dependency_overrides.clear()
        Base.metadata.drop_all(bind=engine)
        engine.dispose()


def test_worker_sends_only_confirmed_active_subscribers_and_deduplicates_delivery(monkeypatch):
    client, engine, factory = setup_client()
    key = Fernet.generate_key().decode("ascii")
    monkeypatch.setattr(settings, "newsletter_pii_encryption_key", key)
    monkeypatch.setattr(settings, "public_app_url", "https://news.example.test")
    sent = []
    monkeypatch.setattr(
        "app.newsletter_worker.send_email",
        lambda recipient, subject, body: sent.append((recipient, subject, body)),
    )
    now = datetime.now(timezone.utc)
    try:
        with factory() as db:
            author = User(email="campaign-author@example.com", password_hash="not-used", role="reporter")
            db.add(author)
            db.flush()
            article = NewsArticle(
                slug="worker-story", title="Worker selected story", subtitle=None,
                summary="A summary that is only taken from the published version.",
                body="A published body for the email campaign test.",
                category_id=None, author_user_id=author.id, status="published",
                current_version_number=1, published_version_number=1, published_at=now,
            )
            db.add(article)
            db.flush()
            db.add(NewsVersion(
                article_id=article.id, version_number=1, title=article.title,
                subtitle=None, summary=article.summary, body=article.body,
                content_type="news", edit_note="worker test", created_by_user_id=author.id,
            ))
            db.add(NewsletterSubscription(
                email_digest=_email_digest("active-reader@example.com"),
                email_ciphertext=_encrypt_email("active-reader@example.com"),
                status="active", verification_token_digest=None, verification_expires_at=None,
                unsubscribe_token_digest=None, unsubscribe_token_ciphertext=None,
                consent_at=now, confirmed_at=now, unsubscribed_at=None,
                created_at=now, updated_at=now,
            ))
            db.add(NewsletterSubscription(
                email_digest=_email_digest("pending-reader@example.com"),
                email_ciphertext=_encrypt_email("pending-reader@example.com"),
                status="pending", verification_token_digest="pending", verification_expires_at=now,
                unsubscribe_token_digest=None, unsubscribe_token_ciphertext=None,
                consent_at=now, confirmed_at=None, unsubscribed_at=None,
                created_at=now, updated_at=now,
            ))
            db.add(NewsletterCampaign(
                name="Worker test", subject="Selected stories",
                introduction="A daily selection from the newsroom.",
                campaign_type="selected_stories", cadence="once", article_slugs=["worker-story"],
                status="scheduled", scheduled_at=now - timedelta(minutes=1),
                next_run_at=now - timedelta(minutes=1), created_by_user_id=author.id,
                created_at=now, updated_at=now,
            ))
            db.commit()

        processed = run_once(factory, now=now, batch_size=10)
        assert processed == 1
        assert len(sent) == 1
        recipient, subject, body = sent[0]
        assert recipient == "active-reader@example.com"
        assert subject == "Selected stories"
        assert "Worker selected story" in body
        assert "/newsletter/unsubscribe?token=" in body
        assert "pending-reader@example.com" not in body

        with factory() as db:
            campaign = db.scalar(select(NewsletterCampaign))
            assert campaign is not None
            assert campaign.status == "sent"
            deliveries = db.scalars(select(NewsletterCampaignDelivery)).all()
            assert len(deliveries) == 1
            assert deliveries[0].status == "sent"
            subscription = db.scalar(select(NewsletterSubscription).where(
                NewsletterSubscription.email_digest == _email_digest("active-reader@example.com")
            ))
            assert subscription is not None and subscription.unsubscribe_token_ciphertext
            assert subscription.unsubscribe_token_digest

        second = run_once(factory, now=now + timedelta(minutes=1), batch_size=10)
        assert second == 0
        assert len(sent) == 1
    finally:
        app.dependency_overrides.clear()
        Base.metadata.drop_all(bind=engine)
        engine.dispose()


def test_daily_digest_generates_a_new_idempotent_delivery_period(monkeypatch):
    _, engine, factory = setup_client()
    key = Fernet.generate_key().decode("ascii")
    monkeypatch.setattr(settings, "newsletter_pii_encryption_key", key)
    monkeypatch.setattr(settings, "public_app_url", "https://news.example.test")
    sent = []
    monkeypatch.setattr("app.newsletter_worker.send_email", lambda *args: sent.append(args))
    now = datetime.now(timezone.utc)
    try:
        with factory() as db:
            author = User(email="daily-author@example.com", password_hash="not-used", role="reporter")
            db.add(author)
            db.flush()
            db.add(NewsletterSubscription(
                email_digest=_email_digest("daily-reader@example.com"),
                email_ciphertext=_encrypt_email("daily-reader@example.com"),
                status="active", verification_token_digest=None, verification_expires_at=None,
                unsubscribe_token_digest=None, unsubscribe_token_ciphertext=None,
                consent_at=now, confirmed_at=now, unsubscribed_at=None,
                created_at=now, updated_at=now,
            ))
            campaign = NewsletterCampaign(
                name="Daily digest", subject="Daily news",
                introduction="The latest public news of the day.",
                campaign_type="daily_digest", cadence="daily", article_slugs=[],
                status="scheduled", scheduled_at=now, next_run_at=now,
                created_by_user_id=author.id, created_at=now, updated_at=now,
            )
            db.add(campaign)
            db.commit()
            campaign_id = campaign.id

        run_once(factory, now=now, batch_size=10)
        next_day = now + timedelta(days=1, minutes=2)
        run_once(factory, now=next_day, batch_size=10)
        with factory() as db:
            campaign = db.get(NewsletterCampaign, campaign_id)
            assert campaign is not None and campaign.status == "scheduled"
            deliveries = db.scalars(select(NewsletterCampaignDelivery).where(
                NewsletterCampaignDelivery.campaign_id == campaign_id
            )).all()
            assert len(deliveries) == 2
            assert len({item.period_key for item in deliveries}) == 2
        assert len(sent) == 2
    finally:
        app.dependency_overrides.clear()
        Base.metadata.drop_all(bind=engine)
        engine.dispose()
