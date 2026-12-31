from datetime import datetime, timedelta, timezone

from fastapi.testclient import TestClient
from sqlalchemy import create_engine, select
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app.database import get_db
from app.main import app
from app.models import Base, NewsArticle, NewsCategory, NewsVersion, User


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


def create_admin(client, factory):
    email = "homepage-admin@example.com"
    password = "a-very-long-homepage-admin-password"
    assert client.post("/api/auth/register", json={"email": email, "password": password}).status_code == 201
    with factory() as db:
        user = db.scalar(select(User).where(User.email == email))
        assert user is not None
        user.role = "super_admin"
        db.commit()
    login = client.post("/api/auth/login", json={"email": email, "password": password})
    assert login.status_code == 200
    return {"Authorization": f"Bearer {login.json()['access_token']}"}


def seed_story(factory, *, slug="homepage-test-story", category_id=None, status="published"):
    with factory() as db:
        author = User(
            email=slug + "@example.com",
            password_hash="not-used-by-homepage-test",
            role="reporter",
            email_verified=True,
            is_active=True,
        )
        db.add(author)
        db.flush()
        article = NewsArticle(
            slug=slug,
            title="Homepage synthetic headline",
            subtitle="Homepage synthetic subtitle",
            summary="Synthetic homepage summary for automated layout tests.",
            body="Synthetic article body for homepage composer tests.",
            category_id=category_id,
            author_user_id=author.id,
            status=status,
            current_version_number=1,
            published_version_number=1 if status == "published" else None,
            published_at=datetime.now(timezone.utc) if status == "published" else None,
        )
        db.add(article)
        db.flush()
        if status == "published":
            db.add(NewsVersion(
                article_id=article.id,
                version_number=1,
                title=article.title,
                subtitle=article.subtitle,
                summary=article.summary,
                body=article.body,
                edit_note="Synthetic homepage test version",
                created_by_user_id=author.id,
            ))
        db.commit()
        return article.id


def test_homepage_layout_is_configurable_and_public_only_returns_published_content():
    client, engine, factory = setup_client()
    try:
        admin = create_admin(client, factory)
        with factory() as db:
            category = NewsCategory(name="Technology", slug="homepage-technology", description="Technology", display_order=10, is_active=True)
            db.add(category)
            db.commit()
            category_id = category.id

        published_id = seed_story(factory, slug="homepage-published-story", category_id=category_id)
        draft_id = seed_story(factory, slug="homepage-draft-story", category_id=category_id, status="draft")
        future_start = (datetime.now(timezone.utc) + timedelta(days=1)).isoformat()

        configured = client.put(
            "/api/homepage/layout",
            headers=admin,
            json={
                "theme": "magazine",
                "sections": [
                    {
                        "section_key": "lead-story", "title": "خبر اصلی", "section_type": "lead",
                        "selected_article_ids": [published_id], "display_order": 5, "story_limit": 1,
                        "is_visible": True, "theme": "image-led",
                    },
                    {
                        "section_key": "breaking-news", "title": "خبر فوری", "section_type": "breaking",
                        "selected_article_ids": [published_id], "display_order": 0, "story_limit": 3,
                        "is_visible": True, "breaking_priority": "critical",
                    },
                    {
                        "section_key": "future-section", "title": "در آینده", "section_type": "latest",
                        "display_order": 10, "story_limit": 5, "is_visible": True, "starts_at": future_start,
                    },
                    {
                        "section_key": "technology", "title": "فناوری", "section_type": "category",
                        "category_id": category_id, "display_order": 20, "story_limit": 5, "is_visible": True,
                    },
                ],
            },
        )
        assert configured.status_code == 200, configured.text
        assert configured.json()["theme"] == "magazine"
        assert len(configured.json()["sections"]) == 4

        public = client.get("/api/homepage/public")
        assert public.status_code == 200
        data = public.json()
        assert data["theme"] == "magazine"
        assert [section["section_key"] for section in data["sections"]] == ["breaking-news", "lead-story", "technology"]
        lead = next(section for section in data["sections"] if section["section_type"] == "lead")
        assert [story["id"] for story in lead["stories"]] == [published_id]
        category_section = next(section for section in data["sections"] if section["section_type"] == "category")
        assert [story["id"] for story in category_section["stories"]] == [published_id]
        breaking = next(section for section in data["sections"] if section["section_type"] == "breaking")
        assert [story["id"] for story in breaking["stories"]] == [published_id]

        no_breaking_selection = client.put(
            "/api/homepage/layout",
            headers=admin,
            json={
                "theme": "editorial",
                "sections": [{
                    "section_key": "breaking-news",
                    "title": "خبر فوری",
                    "section_type": "breaking",
                    "display_order": 0,
                    "story_limit": 3,
                    "is_visible": True,
                    "breaking_priority": "critical",
                }],
            },
        )
        assert no_breaking_selection.status_code == 200, no_breaking_selection.text
        empty_breaking = client.get("/api/homepage/public")
        assert empty_breaking.status_code == 200
        assert empty_breaking.json()["sections"][0]["stories"] == []

        invalid_story = client.put(
            "/api/homepage/layout", headers=admin,
            json={"theme": "editorial", "sections": [{
                "section_key": "draft-selection", "title": "Draft selection", "section_type": "lead",
                "selected_article_ids": [draft_id],
            }]},
        )
        assert invalid_story.status_code == 422, invalid_story.text

        future = datetime.now(timezone.utc) + timedelta(days=2)
        invalid_window = client.put(
            "/api/homepage/layout", headers=admin,
            json={"theme": "editorial", "sections": [{
                "section_key": "invalid-window", "title": "Invalid window", "section_type": "latest",
                "starts_at": future.isoformat(), "ends_at": future_start,
            }]},
        )
        assert invalid_window.status_code == 422, invalid_window.text
    finally:
        app.dependency_overrides.clear()
        Base.metadata.drop_all(bind=engine)
        engine.dispose()


def test_homepage_layout_requires_editorial_administrator():
    client, engine, factory = setup_client()
    try:
        assert client.post(
            "/api/auth/register",
            json={"email": "homepage-reader@example.com", "password": "a-very-long-reader-password"},
        ).status_code == 201
        login = client.post(
            "/api/auth/login",
            json={"email": "homepage-reader@example.com", "password": "a-very-long-reader-password"},
        )
        assert login.status_code == 200
        reader = {"Authorization": f"Bearer {login.json()['access_token']}"}
        response = client.put("/api/homepage/layout", headers=reader, json={"theme": "editorial", "sections": []})
        assert response.status_code == 403
    finally:
        app.dependency_overrides.clear()
        Base.metadata.drop_all(bind=engine)
        engine.dispose()
