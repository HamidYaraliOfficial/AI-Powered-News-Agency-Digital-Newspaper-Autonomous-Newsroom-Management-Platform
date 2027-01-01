from datetime import datetime, timedelta, timezone

from fastapi.testclient import TestClient
from sqlalchemy import create_engine, func, select
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app.database import get_db
from app.email_service import EmailDeliveryError
from app.main import app
from app.models import (
    AuditEvent,
    Base,
    NotificationDigestDelivery,
    NotificationPreference,
    Role,
    User,
    UserRole,
    UserNotification,
)
from app.notification_digest_worker import purge_expired_terminal_deliveries, run_once


def setup_client():
    engine = create_engine(
        "sqlite://",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    factory = sessionmaker(
        bind=engine,
        autoflush=False,
        autocommit=False,
        expire_on_commit=False,
    )
    Base.metadata.create_all(bind=engine)

    def override_get_db():
        db = factory()
        try:
            yield db
        finally:
            db.close()

    app.dependency_overrides[get_db] = override_get_db
    return TestClient(app), engine, factory


def create_user(client, factory, email: str) -> str:
    password = "a-very-long-daily-digest-test-password"
    created = client.post(
        "/api/auth/register",
        json={"email": email, "password": password},
    )
    assert created.status_code == 201, created.text
    with factory() as db:
        user = db.scalar(select(User).where(User.email == email))
        assert user is not None
        user.email_verified = True
        db.add(NotificationPreference(user_id=user.id))
        db.commit()
        return user.id


def add_notification(
    factory,
    *,
    recipient_id: str,
    title: str,
    message: str,
    created_at: datetime,
) -> str:
    with factory() as db:
        item = UserNotification(
            recipient_user_id=recipient_id,
            actor_user_id=None,
            notification_type="assignment_created",
            title=title,
            message=message,
            resource_type="news_assignment",
            resource_id="00000000-0000-0000-0000-000000000001",
            action_url="/newsroom/assignments",
            created_at=created_at,
        )
        db.add(item)
        db.commit()
        db.refresh(item)
        return item.id


def enable_digest(factory, user_id: str, enabled: bool = True) -> None:
    with factory() as db:
        preference = db.get(NotificationPreference, user_id)
        assert preference is not None
        preference.daily_digest_notifications = enabled
        db.commit()


def test_daily_digest_is_opt_in_idempotent_and_contains_only_previous_utc_day_unread_alerts(monkeypatch):
    client, engine, factory = setup_client()
    sent: list[tuple[str, str, str]] = []
    monkeypatch.setattr(
        "app.notification_digest_worker.send_email",
        lambda recipient, subject, body: sent.append((recipient, subject, body)),
    )
    try:
        owner_id = create_user(client, factory, "daily-digest-owner@example.com")
        opted_out_id = create_user(client, factory, "daily-digest-opted-out@example.com")
        enable_digest(factory, owner_id, True)
        enable_digest(factory, opted_out_id, False)

        add_notification(
            factory,
            recipient_id=owner_id,
            title="Yesterday assignment",
            message="A story was assigned to your section.",
            created_at=datetime(2027, 1, 1, 8, 0, tzinfo=timezone.utc),
        )
        add_notification(
            factory,
            recipient_id=owner_id,
            title="Yesterday mention",
            message="A colleague mentioned you in a newsroom conversation.",
            created_at=datetime(2027, 1, 1, 22, 30, tzinfo=timezone.utc),
        )
        add_notification(
            factory,
            recipient_id=owner_id,
            title="Today assignment",
            message="This alert belongs to the next UTC day.",
            created_at=datetime(2027, 1, 2, 0, 5, tzinfo=timezone.utc),
        )
        add_notification(
            factory,
            recipient_id=opted_out_id,
            title="Opted-out alert",
            message="This must not be emailed.",
            created_at=datetime(2027, 1, 1, 13, 0, tzinfo=timezone.utc),
        )

        now = datetime(2027, 1, 2, 8, 5, tzinfo=timezone.utc)
        processed = run_once(factory, now=now)
        assert processed == 1
        assert len(sent) == 1
        recipient, subject, body = sent[0]
        assert recipient == "daily-digest-owner@example.com"
        assert subject == "Your daily newsroom notification digest"
        assert "Yesterday assignment" in body
        assert "Yesterday mention" in body
        assert "Today assignment" not in body
        assert "Opted-out alert" not in body
        assert "2027-01-01" in body

        with factory() as db:
            rows = db.scalars(select(NotificationDigestDelivery)).all()
            assert len(rows) == 1
            assert rows[0].user_id == owner_id
            assert rows[0].period_key == "2027-01-01"
            assert rows[0].notification_count == 2
            assert rows[0].status == "sent"
            assert rows[0].attempt_count == 1

        # A second worker pass in the same period cannot enqueue or send again.
        assert run_once(factory, now=now + timedelta(minutes=5)) == 0
        assert len(sent) == 1
    finally:
        app.dependency_overrides.clear()
        Base.metadata.drop_all(bind=engine)
        engine.dispose()


def test_daily_digest_does_not_run_before_configured_utc_hour_or_without_opt_in(monkeypatch):
    client, engine, factory = setup_client()
    sent: list[tuple[str, str, str]] = []
    monkeypatch.setattr(
        "app.notification_digest_worker.send_email",
        lambda recipient, subject, body: sent.append((recipient, subject, body)),
    )
    try:
        user_id = create_user(client, factory, "digest-disabled@example.com")
        add_notification(
            factory,
            recipient_id=user_id,
            title="Unread item",
            message="This remains in the in-app inbox.",
            created_at=datetime(2027, 1, 1, 10, 0, tzinfo=timezone.utc),
        )
        before_schedule = datetime(2027, 1, 2, 7, 59, tzinfo=timezone.utc)
        assert run_once(factory, now=before_schedule) == 0
        assert sent == []

        at_schedule = datetime(2027, 1, 2, 8, 0, tzinfo=timezone.utc)
        assert run_once(factory, now=at_schedule) == 0
        assert sent == []
        with factory() as db:
            assert db.scalar(select(func.count(NotificationDigestDelivery.id))) == 0
    finally:
        app.dependency_overrides.clear()
        Base.metadata.drop_all(bind=engine)
        engine.dispose()


def test_ambiguous_digest_smtp_result_is_quarantined_without_blind_retry(monkeypatch):
    client, engine, factory = setup_client()
    attempts = 0

    def uncertain_delivery(*args):
        nonlocal attempts
        attempts += 1
        raise EmailDeliveryError("SMTP outcome is unknown", outcome="unknown")

    monkeypatch.setattr(
        "app.notification_digest_worker.send_email",
        uncertain_delivery,
    )
    try:
        user_id = create_user(client, factory, "digest-unknown@example.com")
        enable_digest(factory, user_id, True)
        add_notification(
            factory,
            recipient_id=user_id,
            title="Pending alert",
            message="This email must not be resent after ambiguous SMTP acceptance.",
            created_at=datetime(2027, 1, 1, 11, 0, tzinfo=timezone.utc),
        )
        now = datetime(2027, 1, 2, 8, 0, tzinfo=timezone.utc)
        assert run_once(factory, now=now) == 1
        with factory() as db:
            delivery = db.scalar(select(NotificationDigestDelivery))
            assert delivery is not None
            assert delivery.status == "delivery_unknown"
            assert delivery.next_attempt_at is None
            assert delivery.lease_until is None

        assert run_once(factory, now=now + timedelta(hours=1)) == 0
        assert attempts == 1
    finally:
        app.dependency_overrides.clear()
        Base.metadata.drop_all(bind=engine)
        engine.dispose()


def test_pre_submission_digest_smtp_failure_uses_bounded_retry(monkeypatch):
    client, engine, factory = setup_client()
    attempts = 0
    sent: list[tuple[str, str, str]] = []

    def fail_then_send(recipient, subject, body):
        nonlocal attempts
        attempts += 1
        if attempts == 1:
            raise EmailDeliveryError("Connection failed before DATA", outcome="not_sent")
        sent.append((recipient, subject, body))

    monkeypatch.setattr(
        "app.notification_digest_worker.send_email",
        fail_then_send,
    )
    try:
        user_id = create_user(client, factory, "digest-retry@example.com")
        enable_digest(factory, user_id, True)
        add_notification(
            factory,
            recipient_id=user_id,
            title="Retryable alert",
            message="A known pre-submission failure can be retried safely.",
            created_at=datetime(2027, 1, 1, 12, 0, tzinfo=timezone.utc),
        )
        now = datetime(2027, 1, 2, 8, 0, tzinfo=timezone.utc)
        assert run_once(factory, now=now) == 1
        with factory() as db:
            delivery = db.scalar(select(NotificationDigestDelivery))
            assert delivery is not None
            assert delivery.status == "failed"
            retry_at = delivery.next_attempt_at
            assert retry_at is not None

        # Advance beyond the recorded backoff rather than assuming a wall clock.
        assert run_once(factory, now=retry_at + timedelta(seconds=1)) == 1
        assert attempts == 2
        assert len(sent) == 1
        with factory() as db:
            delivery = db.scalar(select(NotificationDigestDelivery))
            assert delivery is not None
            assert delivery.status == "sent"
            assert delivery.attempt_count == 2
    finally:
        app.dependency_overrides.clear()
        Base.metadata.drop_all(bind=engine)
        engine.dispose()


def test_expired_digest_sending_lease_becomes_unknown_without_resending(monkeypatch):
    client, engine, factory = setup_client()
    sent: list[tuple[str, str, str]] = []
    monkeypatch.setattr(
        "app.notification_digest_worker.send_email",
        lambda recipient, subject, body: sent.append((recipient, subject, body)),
    )
    try:
        user_id = create_user(client, factory, "digest-expired-lease@example.com")
        enable_digest(factory, user_id, True)
        now = datetime(2027, 1, 2, 8, 0, tzinfo=timezone.utc)
        with factory() as db:
            db.add(
                NotificationDigestDelivery(
                    user_id=user_id,
                    period_key="2027-01-01",
                    notification_count=1,
                    status="sending",
                    attempt_count=1,
                    next_attempt_at=None,
                    lease_until=now - timedelta(minutes=1),
                    sent_at=None,
                    last_error_code=None,
                    created_at=now - timedelta(minutes=10),
                    updated_at=now - timedelta(minutes=10),
                )
            )
            db.commit()

        assert run_once(factory, now=now) == 1
        with factory() as db:
            delivery = db.scalar(select(NotificationDigestDelivery))
            assert delivery is not None
            assert delivery.status == "delivery_unknown"
            assert delivery.last_error_code == "worker_lease_expired_after_claim"
        assert sent == []
    finally:
        app.dependency_overrides.clear()
        Base.metadata.drop_all(bind=engine)
        engine.dispose()


def test_opt_out_cancels_a_previously_queued_digest_before_smtp(monkeypatch):
    client, engine, factory = setup_client()
    sent: list[tuple[str, str, str]] = []
    monkeypatch.setattr(
        "app.notification_digest_worker.send_email",
        lambda recipient, subject, body: sent.append((recipient, subject, body)),
    )
    try:
        user_id = create_user(client, factory, "digest-opt-out-after-queue@example.com")
        enable_digest(factory, user_id, True)
        now = datetime(2027, 1, 2, 8, 0, tzinfo=timezone.utc)
        with factory() as db:
            db.add(
                NotificationDigestDelivery(
                    user_id=user_id,
                    period_key="2027-01-01",
                    notification_count=1,
                    status="pending",
                    attempt_count=0,
                    next_attempt_at=now - timedelta(minutes=1),
                    lease_until=None,
                    sent_at=None,
                    last_error_code=None,
                    created_at=now - timedelta(minutes=2),
                    updated_at=now - timedelta(minutes=2),
                )
            )
            preference = db.get(NotificationPreference, user_id)
            assert preference is not None
            preference.daily_digest_notifications = False
            db.commit()

        assert run_once(factory, now=now) == 1
        assert sent == []
        with factory() as db:
            delivery = db.scalar(select(NotificationDigestDelivery))
            assert delivery is not None
            assert delivery.status == "cancelled"
            assert delivery.last_error_code == "recipient_opted_out_or_ineligible"
    finally:
        app.dependency_overrides.clear()
        Base.metadata.drop_all(bind=engine)
        engine.dispose()


def test_daily_digest_preference_is_exposed_and_default_off():
    client, engine, factory = setup_client()
    try:
        password = "a-very-long-digest-preference-password"
        registered = client.post(
            "/api/auth/register",
            json={"email": "digest-preference@example.com", "password": password},
        )
        assert registered.status_code == 201, registered.text
        login = client.post(
            "/api/auth/login",
            json={"email": "digest-preference@example.com", "password": password},
        )
        assert login.status_code == 200, login.text
        headers = {"Authorization": "Bearer " + login.json()["access_token"]}

        defaults = client.get("/api/notifications/preferences", headers=headers)
        assert defaults.status_code == 200, defaults.text
        assert defaults.json()["daily_digest_notifications"] is False

        enabled = client.put(
            "/api/notifications/preferences",
            headers=headers,
            json={"daily_digest_notifications": True},
        )
        assert enabled.status_code == 200, enabled.text
        assert enabled.json()["daily_digest_notifications"] is True

        disabled = client.put(
            "/api/notifications/preferences",
            headers=headers,
            json={"daily_digest_notifications": False},
        )
        assert disabled.status_code == 200
        assert disabled.json()["daily_digest_notifications"] is False
        # The digest toggle does not disable individual in-app notifications.
        assert disabled.json()["assignment_notifications"] is True
        assert disabled.json()["message_notifications"] is True
    finally:
        app.dependency_overrides.clear()
        Base.metadata.drop_all(bind=engine)
        engine.dispose()


def test_digest_operations_endpoint_is_super_admin_only_and_redacts_recipient_identity():
    client, engine, factory = setup_client()
    try:
        admin_id = create_user(client, factory, "digest-ops-admin@example.com")
        reader_id = create_user(client, factory, "digest-ops-reader@example.com")
        password = "a-very-long-daily-digest-test-password"
        admin_login = client.post(
            "/api/auth/login",
            json={"email": "digest-ops-admin@example.com", "password": password},
        )
        reader_login = client.post(
            "/api/auth/login",
            json={"email": "digest-ops-reader@example.com", "password": password},
        )
        assert admin_login.status_code == 200
        assert reader_login.status_code == 200

        with factory() as db:
            role = Role(
                slug="super_admin",
                display_name="Super Admin",
                description="Digest operations test role",
                is_system=True,
                is_active=True,
            )
            db.add(role)
            db.flush()
            db.add(UserRole(user_id=admin_id, role_id=role.id))
            db.add(
                NotificationDigestDelivery(
                    user_id=admin_id,
                    period_key="2027-01-01",
                    notification_count=4,
                    status="delivery_unknown",
                    attempt_count=1,
                    next_attempt_at=None,
                    lease_until=None,
                    sent_at=None,
                    last_error_code="EmailDeliveryError",
                    created_at=datetime(2027, 1, 2, 8, 0, tzinfo=timezone.utc),
                    updated_at=datetime(2027, 1, 2, 8, 0, tzinfo=timezone.utc),
                )
            )
            db.commit()

        admin_headers = {"Authorization": "Bearer " + admin_login.json()["access_token"]}
        reader_headers = {"Authorization": "Bearer " + reader_login.json()["access_token"]}

        response = client.get(
            "/api/admin/operations/notification-digests",
            headers=admin_headers,
        )
        assert response.status_code == 200, response.text
        assert response.json()["status_counts"]["delivery_unknown"] == 1
        assert len(response.json()["delivery_unknown"]) == 1
        row = response.json()["delivery_unknown"][0]
        assert row["period_key"] == "2027-01-01"
        assert row["notification_count"] == 4
        assert row["attempt_count"] == 1
        assert "user_id" not in row
        assert "email" not in row
        assert "message" not in row

        denied = client.get(
            "/api/admin/operations/notification-digests",
            headers=reader_headers,
        )
        assert denied.status_code == 403
    finally:
        app.dependency_overrides.clear()
        Base.metadata.drop_all(bind=engine)
        engine.dispose()


def test_manual_digest_review_is_super_admin_only_audited_and_one_time(monkeypatch):
    client, engine, factory = setup_client()
    try:
        admin_id = create_user(client, factory, "digest-review-admin@example.com")
        reader_id = create_user(client, factory, "digest-review-reader@example.com")
        password = "a-very-long-daily-digest-test-password"
        admin_login = client.post(
            "/api/auth/login",
            json={"email": "digest-review-admin@example.com", "password": password},
        )
        reader_login = client.post(
            "/api/auth/login",
            json={"email": "digest-review-reader@example.com", "password": password},
        )
        assert admin_login.status_code == 200
        assert reader_login.status_code == 200
        admin_headers = {"Authorization": "Bearer " + admin_login.json()["access_token"]}
        reader_headers = {"Authorization": "Bearer " + reader_login.json()["access_token"]}
        enable_digest(factory, admin_id, True)
        sent_messages: list[tuple[str, str, str]] = []
        monkeypatch.setattr(
            "app.notification_digest_worker.send_email",
            lambda recipient, subject, body: sent_messages.append((recipient, subject, body)),
        )
        add_notification(
            factory,
            recipient_id=admin_id,
            title="Reviewed retry alert",
            message="This notification should be delivered after a manually verified non-delivery.",
            created_at=datetime(2026, 12, 31, 12, 0, tzinfo=timezone.utc),
        )

        now = datetime(2027, 1, 2, 8, 0, tzinfo=timezone.utc)
        with factory() as db:
            role = Role(
                slug="super_admin",
                display_name="Super Admin",
                description="Digest manual review test role",
                is_system=True,
                is_active=True,
            )
            db.add(role)
            db.flush()
            db.add(UserRole(user_id=admin_id, role_id=role.id))
            confirmed_sent = NotificationDigestDelivery(
                user_id=admin_id,
                period_key="2027-01-01",
                notification_count=3,
                status="delivery_unknown",
                attempt_count=1,
                next_attempt_at=None,
                lease_until=None,
                sent_at=None,
                last_error_code="smtp_timeout_after_data",
                created_at=now,
                updated_at=now,
            )
            confirmed_not_sent = NotificationDigestDelivery(
                user_id=admin_id,
                period_key="2026-12-31",
                notification_count=2,
                status="delivery_unknown",
                attempt_count=2,
                next_attempt_at=None,
                lease_until=None,
                sent_at=None,
                last_error_code="worker_lease_expired_after_claim",
                created_at=now - timedelta(days=1),
                updated_at=now - timedelta(days=1),
            )
            exhausted = NotificationDigestDelivery(
                user_id=admin_id,
                period_key="2026-12-30",
                notification_count=1,
                status="delivery_unknown",
                attempt_count=5,
                next_attempt_at=None,
                lease_until=None,
                sent_at=None,
                last_error_code="smtp_timeout_after_data",
                created_at=now - timedelta(days=2),
                updated_at=now - timedelta(days=2),
            )
            db.add_all([confirmed_sent, confirmed_not_sent, exhausted])
            db.commit()
            sent_id = confirmed_sent.id
            not_sent_id = confirmed_not_sent.id
            exhausted_id = exhausted.id

        sent_response = client.patch(
            f"/api/admin/operations/notification-digests/{sent_id}/review",
            headers=admin_headers,
            json={
                "resolution": "confirmed_sent",
                "reason": "SMTP provider log confirms the message was accepted with a final queue identifier.",
            },
        )
        assert sent_response.status_code == 200, sent_response.text
        assert sent_response.json()["status"] == "sent"
        assert sent_response.json()["manual_resolution"] == "confirmed_sent"
        assert sent_response.json()["sent_at"] is not None
        assert sent_response.json()["next_attempt_at"] is None

        not_sent_response = client.patch(
            f"/api/admin/operations/notification-digests/{not_sent_id}/review",
            headers=admin_headers,
            json={
                "resolution": "confirmed_not_sent",
                "reason": "Provider log confirms no DATA acceptance and no queued message exists for this delivery.",
            },
        )
        assert not_sent_response.status_code == 200, not_sent_response.text
        assert not_sent_response.json()["status"] == "failed"
        assert not_sent_response.json()["manual_resolution"] == "confirmed_not_sent"
        assert not_sent_response.json()["next_attempt_at"] is not None
        assert not_sent_response.json()["sent_at"] is None
        retry_at = datetime.fromisoformat(not_sent_response.json()["next_attempt_at"])
        assert run_once(factory, now=retry_at + timedelta(seconds=1)) >= 1
        assert len(sent_messages) == 1
        with factory() as db:
            retried = db.get(NotificationDigestDelivery, not_sent_id)
            assert retried is not None
            assert retried.status == "sent"
            assert retried.attempt_count == 3

        replay = client.patch(
            f"/api/admin/operations/notification-digests/{not_sent_id}/review",
            headers=admin_headers,
            json={
                "resolution": "confirmed_not_sent",
                "reason": "A repeated review must never schedule a second retry for the same delivery.",
            },
        )
        assert replay.status_code == 409

        exhausted_response = client.patch(
            f"/api/admin/operations/notification-digests/{exhausted_id}/review",
            headers=admin_headers,
            json={
                "resolution": "confirmed_not_sent",
                "reason": "Provider log confirms the message was not accepted but the retry budget has expired.",
            },
        )
        assert exhausted_response.status_code == 409

        denied = client.patch(
            f"/api/admin/operations/notification-digests/{exhausted_id}/review",
            headers=reader_headers,
            json={
                "resolution": "confirmed_sent",
                "reason": "A reader must not be able to resolve operational delivery uncertainty.",
            },
        )
        assert denied.status_code == 403

        whitespace_reason = client.patch(
            f"/api/admin/operations/notification-digests/{exhausted_id}/review",
            headers=admin_headers,
            json={"resolution": "confirmed_sent", "reason": " " * 24},
        )
        assert whitespace_reason.status_code == 422

        with factory() as db:
            sent_row = db.get(NotificationDigestDelivery, sent_id)
            not_sent_row = db.get(NotificationDigestDelivery, not_sent_id)
            exhausted_row = db.get(NotificationDigestDelivery, exhausted_id)
            assert sent_row is not None
            assert not_sent_row is not None
            assert exhausted_row is not None
            assert sent_row.reviewed_by_user_id == admin_id
            assert not_sent_row.reviewed_by_user_id == admin_id
            assert sent_row.review_note is not None
            assert "SMTP provider log confirms" in sent_row.review_note
            assert exhausted_row.status == "delivery_unknown"

            audit_rows = db.scalars(
                select(AuditEvent).where(
                    AuditEvent.action == "notification_digest.delivery_unknown_reviewed"
                )
            ).all()
            assert len(audit_rows) == 2
            assert all(item.actor_user_id == admin_id for item in audit_rows)
            assert all("reason_length" in item.metadata_json for item in audit_rows)
            assert all("review_note" not in item.metadata_json for item in audit_rows)
            assert all("SMTP provider log confirms" not in str(item.metadata_json) for item in audit_rows)
    finally:
        app.dependency_overrides.clear()
        Base.metadata.drop_all(bind=engine)
        engine.dispose()


def test_digest_retention_deletes_only_old_terminal_rows_and_preserves_audit_history():
    client, engine, factory = setup_client()
    try:
        owner_id = create_user(client, factory, "digest-retention-owner@example.com")
        now = datetime(2027, 1, 2, 8, 0, tzinfo=timezone.utc)
        old = now - timedelta(days=181)
        recent = now - timedelta(days=30)
        future_retry = now + timedelta(days=1)

        with factory() as db:
            terminal_sent = NotificationDigestDelivery(
                user_id=owner_id,
                period_key="2026-06-01",
                notification_count=4,
                status="sent",
                attempt_count=1,
                next_attempt_at=None,
                lease_until=None,
                sent_at=old,
                last_error_code=None,
                created_at=old,
                updated_at=old,
            )
            terminal_cancelled = NotificationDigestDelivery(
                user_id=owner_id,
                period_key="2026-06-02",
                notification_count=0,
                status="cancelled",
                attempt_count=0,
                next_attempt_at=None,
                lease_until=None,
                sent_at=None,
                last_error_code="recipient_opted_out_or_ineligible",
                created_at=old,
                updated_at=old,
            )
            retry_due_later = NotificationDigestDelivery(
                user_id=owner_id,
                period_key="2026-06-03",
                notification_count=2,
                status="failed",
                attempt_count=2,
                next_attempt_at=future_retry,
                lease_until=None,
                sent_at=None,
                last_error_code="smtp_not_sent",
                created_at=old,
                updated_at=old,
            )
            ambiguous = NotificationDigestDelivery(
                user_id=owner_id,
                period_key="2026-06-04",
                notification_count=1,
                status="delivery_unknown",
                attempt_count=1,
                next_attempt_at=None,
                lease_until=None,
                sent_at=None,
                last_error_code="smtp_unknown",
                created_at=old,
                updated_at=old,
            )
            in_flight = NotificationDigestDelivery(
                user_id=owner_id,
                period_key="2026-06-05",
                notification_count=1,
                status="sending",
                attempt_count=1,
                next_attempt_at=None,
                lease_until=now + timedelta(minutes=2),
                sent_at=None,
                last_error_code=None,
                created_at=old,
                updated_at=old,
            )
            pending = NotificationDigestDelivery(
                user_id=owner_id,
                period_key="2026-06-06",
                notification_count=1,
                status="pending",
                attempt_count=0,
                next_attempt_at=now,
                lease_until=None,
                sent_at=None,
                last_error_code=None,
                created_at=old,
                updated_at=old,
            )
            recent_sent = NotificationDigestDelivery(
                user_id=owner_id,
                period_key="2026-12-01",
                notification_count=1,
                status="sent",
                attempt_count=1,
                next_attempt_at=None,
                lease_until=None,
                sent_at=recent,
                last_error_code=None,
                created_at=recent,
                updated_at=recent,
            )
            db.add_all([
                terminal_sent,
                terminal_cancelled,
                retry_due_later,
                ambiguous,
                in_flight,
                pending,
                recent_sent,
            ])
            db.flush()
            db.add(
                AuditEvent(
                    actor_user_id=owner_id,
                    actor_type="user",
                    action="notification_digest.delivery_unknown_reviewed",
                    resource_type="notification_digest_delivery",
                    resource_id=terminal_sent.id,
                    outcome="success",
                    metadata_json={"resolution": "confirmed_sent"},
                    request_id=None,
                    created_at=old,
                )
            )
            ids = {
                "sent": terminal_sent.id,
                "cancelled": terminal_cancelled.id,
                "future_retry": retry_due_later.id,
                "unknown": ambiguous.id,
                "sending": in_flight.id,
                "pending": pending.id,
                "recent": recent_sent.id,
            }
            db.commit()

        deleted = purge_expired_terminal_deliveries(
            factory,
            now=now,
            retention_days=180,
            batch_size=20,
        )
        assert deleted == 2

        with factory() as db:
            remaining = {
                row.id: row
                for row in db.scalars(select(NotificationDigestDelivery)).all()
            }
            assert ids["sent"] not in remaining
            assert ids["cancelled"] not in remaining
            assert ids["future_retry"] in remaining
            assert ids["unknown"] in remaining
            assert ids["sending"] in remaining
            assert ids["pending"] in remaining
            assert ids["recent"] in remaining
            audit = db.scalar(
                select(AuditEvent).where(
                    AuditEvent.resource_id == ids["sent"],
                    AuditEvent.action == "notification_digest.delivery_unknown_reviewed",
                )
            )
            assert audit is not None
    finally:
        app.dependency_overrides.clear()
        Base.metadata.drop_all(bind=engine)
        engine.dispose()
