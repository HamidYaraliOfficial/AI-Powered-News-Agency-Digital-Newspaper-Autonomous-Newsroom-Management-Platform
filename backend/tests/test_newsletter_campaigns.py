from datetime import datetime, timedelta, timezone

from cryptography.fernet import Fernet
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, select, func
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app.config import settings
from app.database import get_db
from app.email_service import EmailDeliveryError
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



def test_ambiguous_smtp_delivery_is_quarantined_until_manager_confirms_outcome(monkeypatch):
    client, engine, factory = setup_client()
    key = Fernet.generate_key().decode("ascii")
    monkeypatch.setattr(settings, "newsletter_pii_encryption_key", key)
    monkeypatch.setattr(settings, "public_app_url", "https://news.example.test")
    smtp_calls = []

    def uncertain_first_send(recipient, subject, body):
        smtp_calls.append((recipient, subject))
        if len(smtp_calls) == 1:
            raise EmailDeliveryError("sanitized uncertain result", outcome="unknown")

    monkeypatch.setattr("app.newsletter_worker.send_email", uncertain_first_send)
    now = datetime.now(timezone.utc)
    try:
        admin_id, admin = create_user(
            client, factory, "newsletter-delivery-review-admin@example.com", "editor_in_chief"
        )
        with factory() as db:
            author = User(email="uncertain-campaign-author@example.com", password_hash="not-used", role="reporter")
            db.add(author)
            db.flush()
            subscription = NewsletterSubscription(
                email_digest=_email_digest("uncertain-reader@example.com"),
                email_ciphertext=_encrypt_email("uncertain-reader@example.com"),
                status="active",
                verification_token_digest=None,
                verification_expires_at=None,
                unsubscribe_token_digest=None,
                unsubscribe_token_ciphertext=None,
                consent_at=now,
                confirmed_at=now,
                unsubscribed_at=None,
                created_at=now,
                updated_at=now,
            )
            campaign = NewsletterCampaign(
                name="SMTP uncertainty review",
                subject="A test newsletter",
                introduction="A message for the ambiguous SMTP state test.",
                campaign_type="custom",
                cadence="once",
                article_slugs=[],
                status="scheduled",
                scheduled_at=now - timedelta(minutes=1),
                next_run_at=now - timedelta(minutes=1),
                created_by_user_id=author.id,
                created_at=now,
                updated_at=now,
            )
            db.add_all([subscription, campaign])
            db.commit()
            campaign_id = campaign.id
            subscription_id = subscription.id

        # The provider call raises after submission began. The worker must not retry it.
        assert run_once(factory, now=now, batch_size=10) == 1
        with factory() as db:
            delivery = db.scalar(
                select(NewsletterCampaignDelivery).where(
                    NewsletterCampaignDelivery.campaign_id == campaign_id,
                    NewsletterCampaignDelivery.subscription_id == subscription_id,
                )
            )
            stored_campaign = db.get(NewsletterCampaign, campaign_id)
            assert delivery is not None
            delivery_id = delivery.id
            assert delivery.status == "delivery_unknown"
            assert delivery.next_attempt_at is None
            assert delivery.last_error_code == "EmailDeliveryError"
            assert stored_campaign is not None and stored_campaign.status == "needs_review"

        # Subsequent worker polls do not automatically send an uncertain message again.
        assert run_once(factory, now=now + timedelta(minutes=2), batch_size=10) == 0
        assert len(smtp_calls) == 1

        campaign_response = client.get("/api/newsletter/campaigns", headers=admin)
        assert campaign_response.status_code == 200, campaign_response.text
        row = next(item for item in campaign_response.json() if item["id"] == campaign_id)
        assert row["status"] == "needs_review"
        assert row["delivery_unknown_count"] == 1

        listed = client.get(f"/api/newsletter/campaigns/{campaign_id}/deliveries", headers=admin)
        assert listed.status_code == 200, listed.text
        assert len(listed.json()) == 1
        assert listed.json()[0]["status"] == "delivery_unknown"
        assert "uncertain-reader@example.com" not in listed.text

        missing_reason = client.post(
            f"/api/newsletter/campaigns/{campaign_id}/deliveries/{delivery_id}/resolve",
            headers=admin,
            json={"decision": "confirm_not_sent_retry", "reason": "short"},
        )
        assert missing_reason.status_code == 422

        resolved = client.post(
            f"/api/newsletter/campaigns/{campaign_id}/deliveries/{delivery_id}/resolve",
            headers=admin,
            json={
                "decision": "confirm_not_sent_retry",
                "reason": "Provider console was checked; the recipient was not accepted.",
            },
        )
        assert resolved.status_code == 200, resolved.text
        assert resolved.json()["status"] == "pending"
        with factory() as db:
            reopened_campaign = db.get(NewsletterCampaign, campaign_id)
            assert reopened_campaign is not None
            assert reopened_campaign.status == "sending"

        # The second send is now allowed only because the manager explicitly confirmed non-delivery.
        assert run_once(factory, now=now + timedelta(minutes=3), batch_size=10) == 1
        assert len(smtp_calls) == 2
        with factory() as db:
            delivery = db.get(NewsletterCampaignDelivery, delivery_id)
            stored_campaign = db.get(NewsletterCampaign, campaign_id)
            assert delivery is not None and delivery.status == "sent"
            assert delivery.attempt_count == 2
            assert stored_campaign is not None and stored_campaign.status == "sent"

        # The read-only resolution path can also settle a separate unknown record as already sent.
        with factory() as db:
            second_subscription = NewsletterSubscription(
                email_digest=_email_digest("already-sent-reader@example.com"),
                email_ciphertext=_encrypt_email("already-sent-reader@example.com"),
                status="active",
                verification_token_digest=None,
                verification_expires_at=None,
                unsubscribe_token_digest=None,
                unsubscribe_token_ciphertext=None,
                consent_at=now,
                confirmed_at=now,
                unsubscribed_at=None,
                created_at=now,
                updated_at=now,
            )
            second_delivery = NewsletterCampaignDelivery(
                campaign_id=campaign_id,
                subscription_id=second_subscription.id,
                period_key="manual-review-test",
                status="delivery_unknown",
                attempt_count=1,
                next_attempt_at=None,
                lease_until=None,
                sent_at=None,
                last_error_code="worker_lease_expired_after_claim",
                created_at=now,
                updated_at=now,
            )
            db.add(second_subscription)
            db.flush()
            second_delivery.subscription_id = second_subscription.id
            db.add(second_delivery)
            db.commit()
            second_delivery_id = second_delivery.id

        marked_sent = client.post(
            f"/api/newsletter/campaigns/{campaign_id}/deliveries/{second_delivery_id}/resolve",
            headers=admin,
            json={
                "decision": "mark_sent",
                "reason": "SMTP provider activity confirms successful acceptance for this recipient.",
            },
        )
        assert marked_sent.status_code == 200, marked_sent.text
        assert marked_sent.json()["status"] == "sent"
        assert marked_sent.json()["sent_at"] is not None

        # A non-manager cannot inspect or resolve campaign delivery records.
        _, reader = create_user(
            client, factory, "newsletter-delivery-review-reader@example.com", "reader"
        )
        assert client.get(
            f"/api/newsletter/campaigns/{campaign_id}/deliveries",
            headers=reader,
        ).status_code == 403
    finally:
        app.dependency_overrides.clear()
        Base.metadata.drop_all(bind=engine)
        engine.dispose()



def test_expired_sending_lease_becomes_unknown_without_resending(monkeypatch):
    _, engine, factory = setup_client()
    monkeypatch.setattr(settings, "newsletter_pii_encryption_key", Fernet.generate_key().decode("ascii"))
    monkeypatch.setattr(settings, "public_app_url", "https://news.example.test")
    now = datetime.now(timezone.utc)
    send_calls = []
    monkeypatch.setattr(
        "app.newsletter_worker.send_email",
        lambda *args: send_calls.append(args),
    )
    try:
        with factory() as db:
            author = User(email="lease-expiry-author@example.com", password_hash="not-used", role="reporter")
            db.add(author)
            db.flush()
            subscription = NewsletterSubscription(
                email_digest=_email_digest("lease-expiry-reader@example.com"),
                email_ciphertext=_encrypt_email("lease-expiry-reader@example.com"),
                status="active",
                verification_token_digest=None,
                verification_expires_at=None,
                unsubscribe_token_digest=None,
                unsubscribe_token_ciphertext=None,
                consent_at=now,
                confirmed_at=now,
                unsubscribed_at=None,
                created_at=now,
                updated_at=now,
            )
            campaign = NewsletterCampaign(
                name="Expired SMTP worker lease",
                subject="Lease test",
                introduction="A message whose worker stopped unexpectedly.",
                campaign_type="custom",
                cadence="once",
                article_slugs=[],
                status="sending",
                scheduled_at=now - timedelta(minutes=10),
                next_run_at=None,
                created_by_user_id=author.id,
                created_at=now,
                updated_at=now,
            )
            db.add_all([subscription, campaign])
            db.flush()
            delivery = NewsletterCampaignDelivery(
                campaign_id=campaign.id,
                subscription_id=subscription.id,
                period_key="once",
                status="sending",
                attempt_count=1,
                next_attempt_at=None,
                lease_until=now - timedelta(seconds=1),
                sent_at=None,
                last_error_code=None,
                created_at=now - timedelta(minutes=6),
                updated_at=now - timedelta(minutes=6),
            )
            db.add(delivery)
            db.commit()
            campaign_id, delivery_id = campaign.id, delivery.id

        assert run_once(factory, now=now, batch_size=10) == 1
        assert send_calls == []
        with factory() as db:
            delivery = db.get(NewsletterCampaignDelivery, delivery_id)
            campaign = db.get(NewsletterCampaign, campaign_id)
            assert delivery is not None
            assert delivery.status == "delivery_unknown"
            assert delivery.last_error_code == "worker_lease_expired_after_claim"
            assert delivery.next_attempt_at is None
            assert campaign is not None and campaign.status == "needs_review"

        # Repeated polling cannot reclaim an expired, ambiguous submission.
        assert run_once(factory, now=now + timedelta(minutes=1), batch_size=10) == 0
        assert send_calls == []
    finally:
        app.dependency_overrides.clear()
        Base.metadata.drop_all(bind=engine)
        engine.dispose()



def test_pre_submission_smtp_failure_uses_bounded_retry_not_manual_review(monkeypatch):
    _, engine, factory = setup_client()
    monkeypatch.setattr(settings, "newsletter_pii_encryption_key", Fernet.generate_key().decode("ascii"))
    monkeypatch.setattr(settings, "public_app_url", "https://news.example.test")
    calls = []

    def fail_before_submission_then_succeed(recipient, subject, body):
        calls.append(recipient)
        if len(calls) == 1:
            raise EmailDeliveryError("connection failed before SMTP submission", outcome="not_sent")

    monkeypatch.setattr("app.newsletter_worker.send_email", fail_before_submission_then_succeed)
    now = datetime.now(timezone.utc)
    try:
        with factory() as db:
            author = User(email="pre-submit-retry-author@example.com", password_hash="not-used", role="reporter")
            db.add(author)
            db.flush()
            subscription = NewsletterSubscription(
                email_digest=_email_digest("pre-submit-reader@example.com"),
                email_ciphertext=_encrypt_email("pre-submit-reader@example.com"),
                status="active",
                verification_token_digest=None,
                verification_expires_at=None,
                unsubscribe_token_digest=None,
                unsubscribe_token_ciphertext=None,
                consent_at=now,
                confirmed_at=now,
                unsubscribed_at=None,
                created_at=now,
                updated_at=now,
            )
            campaign = NewsletterCampaign(
                name="Pre-submit retry",
                subject="Retry after connection failure",
                introduction="A retryable pre-submit failure test.",
                campaign_type="custom",
                cadence="once",
                article_slugs=[],
                status="scheduled",
                scheduled_at=now - timedelta(minutes=1),
                next_run_at=now - timedelta(minutes=1),
                created_by_user_id=author.id,
                created_at=now,
                updated_at=now,
            )
            db.add_all([subscription, campaign])
            db.commit()
            campaign_id, subscription_id = campaign.id, subscription.id

        assert run_once(factory, now=now, batch_size=10) == 1
        with factory() as db:
            delivery = db.scalar(
                select(NewsletterCampaignDelivery).where(
                    NewsletterCampaignDelivery.campaign_id == campaign_id,
                    NewsletterCampaignDelivery.subscription_id == subscription_id,
                )
            )
            stored_campaign = db.get(NewsletterCampaign, campaign_id)
            assert delivery is not None
            assert delivery.status == "failed"
            assert delivery.next_attempt_at is not None
            assert stored_campaign is not None and stored_campaign.status == "sending"

        assert run_once(factory, now=now + timedelta(seconds=61), batch_size=10) == 1
        assert calls == ["pre-submit-reader@example.com", "pre-submit-reader@example.com"]
        with factory() as db:
            delivery = db.scalar(
                select(NewsletterCampaignDelivery).where(
                    NewsletterCampaignDelivery.campaign_id == campaign_id,
                    NewsletterCampaignDelivery.subscription_id == subscription_id,
                )
            )
            stored_campaign = db.get(NewsletterCampaign, campaign_id)
            assert delivery is not None and delivery.status == "sent"
            assert delivery.attempt_count == 2
            assert stored_campaign is not None and stored_campaign.status == "sent"
    finally:
        app.dependency_overrides.clear()
        Base.metadata.drop_all(bind=engine)
        engine.dispose()



def test_smtp_service_marks_pre_submit_failure_safe_and_post_submit_failure_unknown(monkeypatch):
    from app.email_service import send_email

    monkeypatch.setattr(settings, "smtp_host", "smtp.example.test")
    monkeypatch.setattr(settings, "smtp_port", 587)
    monkeypatch.setattr(settings, "smtp_from_email", "news@example.test")
    monkeypatch.setattr(settings, "smtp_starttls", False)
    monkeypatch.setattr(settings, "smtp_username", "")
    monkeypatch.setattr(settings, "smtp_password", "")

    class ConnectionFailure:
        def __init__(self, *args, **kwargs):
            raise OSError("private SMTP host detail")

    monkeypatch.setattr("app.email_service.smtplib.SMTP", ConnectionFailure)
    try:
        send_email("reader@example.test", "Test", "Body")
    except EmailDeliveryError as exc:
        assert exc.outcome == "not_sent"
        assert "private SMTP host detail" not in str(exc)
    else:
        raise AssertionError("A connection failure must raise EmailDeliveryError")

    class SubmissionTimeout:
        def __init__(self, *args, **kwargs):
            pass

        def __enter__(self):
            return self

        def __exit__(self, exc_type, exc, tb):
            return False

        def ehlo(self):
            return None

        def send_message(self, message):
            raise TimeoutError("private post-DATA socket detail")

    monkeypatch.setattr("app.email_service.smtplib.SMTP", SubmissionTimeout)
    try:
        send_email("reader@example.test", "Test", "Body")
    except EmailDeliveryError as exc:
        assert exc.outcome == "unknown"
        assert "private post-DATA socket detail" not in str(exc)
    else:
        raise AssertionError("A post-submission timeout must be classified as unknown")
