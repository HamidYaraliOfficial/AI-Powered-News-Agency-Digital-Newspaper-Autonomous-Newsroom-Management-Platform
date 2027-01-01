from datetime import datetime, timedelta, timezone

from fastapi.testclient import TestClient
from sqlalchemy import create_engine, select
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app.database import get_db
from app.main import app
from app.models import Base, NewsArticle, NewsLifecycleEvent, NewsVersion, User, utc_now
from app.news_scheduler import run_one_due_publication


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


def create_role_user(client, factory, email, password, role):
    created = client.post(
        "/api/auth/register",
        json={"email": email, "password": password},
    )
    assert created.status_code == 201
    with factory() as db:
        user = db.scalar(select(User).where(User.email == email))
        assert user is not None
        user.role = role
        db.commit()
    login = client.post(
        "/api/auth/login",
        json={"email": email, "password": password},
    )
    assert login.status_code == 200
    return {"Authorization": f"Bearer {login.json()['access_token']}"}


def setup_roles(client, factory, suffix):
    author = create_role_user(
        client, factory, f"author-{suffix}@example.com",
        "a-very-long-author-lifecycle-password", "reporter"
    )
    reviewer = create_role_user(
        client, factory, f"reviewer-{suffix}@example.com",
        "a-very-long-reviewer-lifecycle-password", "section_editor"
    )
    publisher = create_role_user(
        client, factory, f"publisher-{suffix}@example.com",
        "a-very-long-publisher-lifecycle-password", "editor_in_chief"
    )
    fact_checker = create_role_user(
        client, factory, f"fact-{suffix}@example.com",
        "a-very-long-fact-lifecycle-password", "fact_checker"
    )
    return author, reviewer, publisher, fact_checker


def create_and_approve(client, factory, *, slug, suffix):
    author, reviewer, publisher, fact_checker = setup_roles(client, factory, suffix)
    created = client.post(
        "/api/news/drafts",
        headers=author,
        json={
            "slug": slug,
            "title": "A Synthetic News Lifecycle Story",
            "subtitle": "A non-public testing subtitle",
            "summary": "A fictional story summary used exclusively for publication lifecycle tests.",
            "body": "This fictional article body is used only to test scheduling, corrections, unpublishing and retraction.",
            "edit_note": "Initial lifecycle test draft",
        },
    )
    assert created.status_code == 201, created.text
    article = created.json()
    source = client.post(
        f"/api/news/{article['id']}/sources",
        headers=author,
        json={
            "title": "Synthetic test evidence",
            "url": "https://example.com/lifecycle-source-v1",
            "source_type": "official",
            "note": "Synthetic source; not a real report.",
        },
    )
    assert source.status_code == 201, source.text
    submitted = client.post(
        f"/api/news/{article['id']}/submit",
        headers=author,
    )
    assert submitted.status_code == 200, submitted.text

    fact_check = client.post(
        f"/api/news/{article['id']}/fact-check",
        headers=fact_checker,
        json={
            "decision": "verified",
            "evidence_items": [{
                "claim": "This synthetic article describes a fictional city council report.",
                "source_title": "Synthetic test evidence",
                "source_url": "https://example.com/lifecycle-source-v1",
                "finding": "The fictional claim is represented by a synthetic test evidence item.",
            }],
            "note": "Synthetic test fact-check record only.",
        },
    )
    assert fact_check.status_code == 201, fact_check.text
    decision = client.post(
        f"/api/news/{article['id']}/decision",
        headers=reviewer,
        json={"decision": "approved", "note": "Independent synthetic test approval."},
    )
    assert decision.status_code == 200, decision.text
    return article["id"], author, reviewer, publisher, fact_checker


def test_scheduled_publication_is_due_worker_driven_and_version_gated():
    client, engine, factory = setup_client()
    try:
        article_id, author, reviewer, publisher, fact_checker = create_and_approve(
            client, factory, slug="scheduled-news-lifecycle-test", suffix="scheduled"
        )
        scheduled_for = datetime.now(timezone.utc) + timedelta(hours=2)
        scheduled = client.post(
            f"/api/news/{article_id}/schedule",
            headers=publisher,
            json={
                "scheduled_publish_at": scheduled_for.isoformat(),
                "note": "Scheduled after independent reviews passed.",
            },
        )
        assert scheduled.status_code == 200, scheduled.text
        assert scheduled.json()["status"] == "scheduled"
        assert scheduled.json()["scheduled_publish_at"] is not None
        assert client.get("/api/news/scheduled-news-lifecycle-test").status_code == 404

        not_due = run_one_due_publication(factory, now=scheduled_for - timedelta(minutes=5))
        assert not_due is False

        due = run_one_due_publication(factory, now=scheduled_for + timedelta(minutes=1))
        assert due is True

        public_detail = client.get("/api/news/scheduled-news-lifecycle-test")
        assert public_detail.status_code == 200
        assert public_detail.json()["version_number"] == 1

        with factory() as db:
            article = db.get(NewsArticle, article_id)
            events = db.scalars(
                select(NewsLifecycleEvent)
                .where(NewsLifecycleEvent.article_id == article_id)
                .order_by(NewsLifecycleEvent.created_at)
            ).all()
            assert article is not None and article.status == "published"
            assert article.scheduled_publish_at is None
            assert article.published_version_number == 1
            assert [event.event_type for event in events] == ["scheduled", "scheduled_publish"]
    finally:
        app.dependency_overrides.clear()
        Base.metadata.drop_all(bind=engine)
        engine.dispose()


def test_scheduler_blocks_a_due_article_when_fact_check_is_no_longer_valid():
    client, engine, factory = setup_client()
    try:
        article_id, author, reviewer, publisher, fact_checker = create_and_approve(
            client, factory, slug="blocked-schedule-lifecycle-test", suffix="blocked"
        )
        scheduled_for = datetime.now(timezone.utc) + timedelta(hours=1)
        scheduled = client.post(
            f"/api/news/{article_id}/schedule",
            headers=publisher,
            json={"scheduled_publish_at": scheduled_for.isoformat()},
        )
        assert scheduled.status_code == 200

        with factory() as db:
            from app.models import NewsFactCheck
            record = db.scalar(
                select(NewsFactCheck).where(NewsFactCheck.article_id == article_id)
            )
            assert record is not None
            record.decision = "disputed"
            db.commit()

        due = run_one_due_publication(factory, now=scheduled_for + timedelta(seconds=1))
        assert due is True
        assert client.get("/api/news/blocked-schedule-lifecycle-test").status_code == 404

        with factory() as db:
            article = db.get(NewsArticle, article_id)
            events = db.scalars(
                select(NewsLifecycleEvent).where(NewsLifecycleEvent.article_id == article_id)
            ).all()
            assert article is not None
            assert article.status == "approved"
            assert article.scheduled_publish_at is None
            assert events[-1].event_type == "schedule_blocked"
    finally:
        app.dependency_overrides.clear()
        Base.metadata.drop_all(bind=engine)
        engine.dispose()


def test_correction_keeps_old_public_version_until_new_version_passes_all_gates():
    client, engine, factory = setup_client()
    try:
        article_id, author, reviewer, publisher, fact_checker = create_and_approve(
            client, factory, slug="correction-lifecycle-test", suffix="correction"
        )
        original_publish = client.post(
            f"/api/news/{article_id}/publish",
            headers=publisher,
        )
        assert original_publish.status_code == 200, original_publish.text
        original = client.get("/api/news/correction-lifecycle-test")
        assert original.status_code == 200
        original_body = original.json()["body"]

        correction = client.post(
            f"/api/news/{article_id}/correction",
            headers=publisher,
            json={
                "title": "A Corrected Synthetic News Lifecycle Story",
                "subtitle": "Correction version testing",
                "summary": "A corrected fictional story summary for the publication lifecycle test.",
                "body": "This corrected fictional article body replaces the prior synthetic body after editorial review.",
                "correction_note": "The prior synthetic report contained an inaccurate fictional number that required correction.",
            },
        )
        assert correction.status_code == 201, correction.text
        assert correction.json()["status"] == "correction_draft"
        assert correction.json()["current_version_number"] == 2
        assert correction.json()["published_version_number"] == 1

        still_public = client.get("/api/news/correction-lifecycle-test")
        assert still_public.status_code == 200
        assert still_public.json()["version_number"] == 1
        assert still_public.json()["body"] == original_body

        source_v2 = client.post(
            f"/api/news/{article_id}/sources",
            headers=author,
            json={
                "title": "Correction evidence for version 2",
                "url": "https://example.com/lifecycle-source-v2",
                "source_type": "official",
                "note": "Synthetic version-2 source.",
            },
        )
        assert source_v2.status_code == 201
        submitted = client.post(f"/api/news/{article_id}/submit", headers=author)
        assert submitted.status_code == 200
        assert submitted.json()["status"] == "correction_submitted"

        fact_check_v2 = client.post(
            f"/api/news/{article_id}/fact-check",
            headers=fact_checker,
            json={
                "decision": "verified",
                "evidence_items": [{
                    "claim": "This corrected synthetic story uses the replacement fictional number.",
                    "source_title": "Correction evidence for version 2",
                    "source_url": "https://example.com/lifecycle-source-v2",
                    "finding": "The updated fictional claim is reflected by the synthetic test evidence.",
                }],
                "note": "Version 2 correction fact-check.",
            },
        )
        assert fact_check_v2.status_code == 201
        approved = client.post(
            f"/api/news/{article_id}/decision",
            headers=reviewer,
            json={"decision": "approved", "note": "Corrected version independently approved."},
        )
        assert approved.status_code == 200
        assert approved.json()["status"] == "correction_approved"

        republished = client.post(f"/api/news/{article_id}/publish", headers=publisher)
        assert republished.status_code == 200
        public_v2 = client.get("/api/news/correction-lifecycle-test")
        assert public_v2.status_code == 200
        assert public_v2.json()["version_number"] == 2
        assert public_v2.json()["body"] != original_body
        assert public_v2.json()["public_notice_type"] == "correction"
        assert "اصلاح" in public_v2.json()["public_notice"]

        notice = client.get("/api/news/public-notice/correction-lifecycle-test")
        assert notice.status_code == 200
        assert notice.json()["notice_type"] == "correction"
        assert "نسخهٔ تأییدشده" in notice.json()["message"]
        assert "inaccurate fictional number" not in notice.text

        public_timeline = client.get("/api/news/correction-lifecycle-test/timeline")
        assert public_timeline.status_code == 200, public_timeline.text
        assert [item["event_type"] for item in public_timeline.json()["items"]] == [
            "published", "correction_published"
        ]
        assert all(
            "actor_user_id" not in item and "note" not in item and "details_json" not in item
            for item in public_timeline.json()["items"]
        )
        assert "inaccurate fictional number" not in public_timeline.text
        assert "independently approved" not in public_timeline.text

        with factory() as db:
            events = db.scalars(
                select(NewsLifecycleEvent)
                .where(NewsLifecycleEvent.article_id == article_id)
                .order_by(NewsLifecycleEvent.created_at)
            ).all()
            assert [event.event_type for event in events] == [
                "published", "correction_started", "correction_published"
            ]
    finally:
        app.dependency_overrides.clear()
        Base.metadata.drop_all(bind=engine)
        engine.dispose()


def test_unpublish_and_retract_remove_public_visibility_and_keep_audit_history():
    client, engine, factory = setup_client()
    try:
        article_id, author, reviewer, publisher, fact_checker = create_and_approve(
            client, factory, slug="retract-lifecycle-test", suffix="retract"
        )
        published = client.post(f"/api/news/{article_id}/publish", headers=publisher)
        assert published.status_code == 200
        assert client.get("/api/news/retract-lifecycle-test").status_code == 200

        unpublished = client.post(
            f"/api/news/{article_id}/unpublish",
            headers=publisher,
            json={"reason": "A temporary distribution issue requires removing the story from public view."},
        )
        assert unpublished.status_code == 200
        assert unpublished.json()["status"] == "unpublished"
        assert client.get("/api/news/retract-lifecycle-test").status_code == 404

        withdrawal_timeline = client.get("/api/news/retract-lifecycle-test/timeline")
        assert withdrawal_timeline.status_code == 200, withdrawal_timeline.text
        assert [item["event_type"] for item in withdrawal_timeline.json()["items"]] == [
            "published", "unpublished"
        ]
        assert "temporary distribution issue" not in withdrawal_timeline.text

        retracted = client.post(
            f"/api/news/{article_id}/retract",
            headers=publisher,
            json={"reason": "The publication has determined that the story must be formally retracted after a material reporting failure."},
        )
        assert retracted.status_code == 200
        assert retracted.json()["status"] == "retracted"
        assert retracted.json()["retracted_at"] is not None
        public_notice = client.get("/api/news/public-notice/retract-lifecycle-test")
        assert public_notice.status_code == 200
        assert public_notice.json()["notice_type"] == "retraction"
        assert "ابطال شده" not in public_notice.json()["message"] or "پس گرفته" in public_notice.json()["message"]
        assert "material reporting failure" not in public_notice.text
        assert client.get("/api/news/retract-lifecycle-test").status_code == 404
        retraction_timeline = client.get("/api/news/retract-lifecycle-test/timeline")
        assert retraction_timeline.status_code == 200, retraction_timeline.text
        assert [item["event_type"] for item in retraction_timeline.json()["items"]] == [
            "published", "unpublished", "retracted"
        ]
        assert "material reporting failure" not in retraction_timeline.text
        assert client.get("/api/news").json() == []
        assert client.get("/api/news/retract-lifecycle-test").status_code == 404

        with factory() as db:
            events = db.scalars(
                select(NewsLifecycleEvent)
                .where(NewsLifecycleEvent.article_id == article_id)
                .order_by(NewsLifecycleEvent.created_at)
            ).all()
            assert [event.event_type for event in events] == ["published", "unpublished", "retracted"]
            assert db.get(NewsArticle, article_id).published_version_number == 1
    finally:
        app.dependency_overrides.clear()
        Base.metadata.drop_all(bind=engine)
        engine.dispose()



def test_scheduler_blocks_publication_if_scheduling_publisher_loses_role():
    client, engine, factory = setup_client()
    try:
        article_id, author, reviewer, publisher, fact_checker = create_and_approve(
            client,
            factory,
            slug="revoked-scheduler-role-test",
            suffix="revoked-scheduler",
        )
        scheduled_for = datetime.now(timezone.utc) + timedelta(hours=1)
        schedule = client.post(
            f"/api/news/{article_id}/schedule",
            headers=publisher,
            json={"scheduled_publish_at": scheduled_for.isoformat()},
        )
        assert schedule.status_code == 200

        with factory() as db:
            publisher_user = db.scalar(
                select(User).where(User.email == "publisher-revoked-scheduler@example.com")
            )
            assert publisher_user is not None
            publisher_user.role = "reporter"
            db.commit()

        processed = run_one_due_publication(
            factory,
            now=scheduled_for + timedelta(seconds=5),
        )
        assert processed is True
        assert client.get("/api/news/revoked-scheduler-role-test").status_code == 404

        with factory() as db:
            article = db.get(NewsArticle, article_id)
            events = db.scalars(
                select(NewsLifecycleEvent)
                .where(NewsLifecycleEvent.article_id == article_id)
                .order_by(NewsLifecycleEvent.created_at)
            ).all()
            assert article is not None
            assert article.status == "approved"
            assert article.scheduled_publish_at is None
            assert events[-1].event_type == "schedule_blocked"
            assert "scheduler_role_no_longer_authorized" in (events[-1].details_json or {}).get("reason", "")
    finally:
        app.dependency_overrides.clear()
        Base.metadata.drop_all(bind=engine)
        engine.dispose()
