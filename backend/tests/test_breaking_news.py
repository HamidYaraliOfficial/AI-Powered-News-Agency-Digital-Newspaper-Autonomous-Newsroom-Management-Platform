from datetime import datetime, timedelta, timezone

from fastapi.testclient import TestClient
from sqlalchemy import create_engine, select
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app.database import get_db
from app.main import app
from app.models import Base, BreakingNewsItem, NewsArticle, NewsVersion, User


def setup_client():
    engine = create_engine("sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool)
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


def register_role(client, factory, email, password, role):
    response = client.post("/api/auth/register", json={"email": email, "password": password})
    assert response.status_code == 201, response.text
    with factory() as db:
        user = db.scalar(select(User).where(User.email == email))
        user.role = role
        db.commit()
    login = client.post("/api/auth/login", json={"email": email, "password": password})
    assert login.status_code == 200, login.text
    return {"Authorization": f"Bearer {login.json()['access_token']}"}


def seed_published_article(factory, slug="breaking-news-test"):
    with factory() as db:
        author = User(email=slug+"@example.com", password_hash="not-used", role="reporter", email_verified=True, is_active=True)
        db.add(author)
        db.flush()
        article = NewsArticle(
            slug=slug,
            title="Breaking headline",
            subtitle=None,
            summary="Published article summary for the breaking news integration test.",
            body="A sufficiently long published article body for a newsroom alert.",
            category_id=None,
            author_user_id=author.id,
            status="published",
            current_version_number=1,
            published_version_number=1,
            published_at=datetime.now(timezone.utc),
        )
        db.add(article)
        db.flush()
        db.add(NewsVersion(
            article_id=article.id,
            version_number=1,
            title="Breaking headline",
            subtitle=None,
            summary=article.summary,
            body=article.body,
            edit_note="test",
            created_by_user_id=author.id,
        ))
        db.commit()
        return article.id


def test_breaking_news_admin_create_priority_schedule_and_public_expiry():
    client, engine, factory = setup_client()
    try:
        admin = register_role(client, factory, "breaking-admin@example.com", "a-breaking-admin-password", "super_admin")
        article_id = seed_published_article(factory)
        start = datetime.now(timezone.utc) - timedelta(minutes=1)
        end = datetime.now(timezone.utc) + timedelta(hours=1)
        created = client.post("/api/breaking-news", headers=admin, json={
            "article_id": article_id,
            "priority": "critical",
            "starts_at": start.isoformat(),
            "ends_at": end.isoformat(),
            "internal_note": "Test alert routing",
        })
        assert created.status_code == 201, created.text
        assert created.json()["priority"] == "critical"
        public = client.get("/api/breaking-news")
        assert public.status_code == 200, public.text
        assert len(public.json()) == 1
        assert public.json()[0]["slug"] == "breaking-news-test"
        assert "internal_note" not in public.json()[0]
        expired = client.patch("/api/breaking-news/"+created.json()["id"], headers=admin, json={"ends_at": (datetime.now(timezone.utc)-timedelta(minutes=1)).isoformat()})
        assert expired.status_code == 422, expired.text
        deactivated = client.delete("/api/breaking-news/"+created.json()["id"], headers=admin)
        assert deactivated.status_code == 200
        assert deactivated.json()["is_active"] is False
        assert client.get("/api/breaking-news").json() == []
    finally:
        app.dependency_overrides.clear()
        Base.metadata.drop_all(bind=engine)
        engine.dispose()


def test_breaking_news_rejects_unpublished_article_and_reader_cannot_manage():
    client, engine, factory = setup_client()
    try:
        reader = register_role(client, factory, "breaking-reader@example.com", "a-breaking-reader-password", "reader")
        rejected = client.post("/api/breaking-news", headers=reader, json={"article_id": "missing"})
        assert rejected.status_code == 403
        listing = client.get("/api/breaking-news/manage", headers=reader)
        assert listing.status_code == 403
        with factory() as db:
            author = User(email="breaking-draft-author@example.com", password_hash="not-used", role="reporter", email_verified=True, is_active=True)
            db.add(author)
            db.flush()
            draft = NewsArticle(
                slug="breaking-draft",
                title="Unpublished",
                subtitle=None,
                summary="Draft summary should never become a public breaking headline.",
                body="Draft body that remains private.",
                category_id=None,
                author_user_id=author.id,
                status="draft",
                current_version_number=1,
                published_version_number=None,
                published_at=None,
            )
            db.add(draft)
            db.commit()
            draft_id = draft.id
        admin = register_role(client, factory, "breaking-admin-two@example.com", "a-breaking-admin-password-two", "super_admin")
        rejected = client.post("/api/breaking-news", headers=admin, json={"article_id": draft_id})
        assert rejected.status_code == 422, rejected.text
    finally:
        app.dependency_overrides.clear()
        Base.metadata.drop_all(bind=engine)
        engine.dispose()
