from datetime import datetime, timezone

from fastapi.testclient import TestClient
from sqlalchemy import create_engine, select
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app.database import get_db
from app.main import app
from app.models import Base, NewsArticle, NewsVersion, ReporterProfile, User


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


def register_user(client, factory, email, password, role):
    response = client.post("/api/auth/register", json={"email": email, "password": password})
    assert response.status_code == 201, response.text
    with factory() as db:
        user = db.scalar(select(User).where(User.email == email))
        assert user is not None
        user.role = role
        db.commit()
        user_id = user.id
    login = client.post("/api/auth/login", json={"email": email, "password": password})
    assert login.status_code == 200, login.text
    return user_id, {"Authorization": f"Bearer {login.json()['access_token']}"}


def seed_published_story(factory, author_id, slug):
    with factory() as db:
        article = NewsArticle(
            slug=slug,
            title="Private ORM headline",
            subtitle=None,
            summary="A publicly published reporter story for profile verification.",
            body="A sufficiently long article body that is visible to the public.",
            category_id=None,
            author_user_id=author_id,
            status="published",
            current_version_number=1,
            published_version_number=1,
            published_at=datetime.now(timezone.utc),
        )
        db.add(article)
        db.flush()
        db.add(
            NewsVersion(
                article_id=article.id,
                version_number=1,
                title="Published profile story",
                subtitle=None,
                summary="A publicly published reporter story for profile verification.",
                body="A sufficiently long article body that is visible to the public.",
                edit_note="Reporter profile test",
                created_by_user_id=author_id,
            )
        )
        db.commit()
        return article.id


def test_reporter_can_create_private_profile_then_admin_publish_it_and_public_api_is_minimal():
    client, engine, factory = setup_client()
    try:
        reporter_id, reporter_headers = register_user(
            client, factory, "profile-reporter@example.com", "a-long-reporter-password", "reporter"
        )
        article_id = seed_published_story(factory, reporter_id, "profile-published-story")

        created = client.put(
            "/api/reporters/me",
            headers=reporter_headers,
            json={
                "slug": "hamid-news-reporter",
                "display_name": "خبرنگار نمونه",
                "job_title": "خبرنگار فناوری",
                "expertise": ["فناوری", "امنیت شبکه"],
                "biography": "زندگینامه عمومی خبرنگار.",
                "image_url": "https://cdn.example.com/reporters/sample.jpg",
            },
        )
        assert created.status_code == 200, created.text
        assert created.json()["is_public"] is False
        assert client.get("/api/reporters").json() == []
        assert client.get("/api/reporters/hamid-news-reporter").status_code == 404

        _, admin_headers = register_user(
            client, factory, "profile-admin@example.com", "a-long-admin-password", "super_admin"
        )
        approved = client.put(
            f"/api/reporters/manage/{reporter_id}",
            headers=admin_headers,
            json={
                "slug": "hamid-news-reporter",
                "display_name": "خبرنگار نمونه",
                "job_title": "خبرنگار فناوری",
                "expertise": ["فناوری", "امنیت شبکه"],
                "biography": "زندگینامه عمومی خبرنگار.",
                "image_url": "https://cdn.example.com/reporters/sample.jpg",
                "is_public": True,
            },
        )
        assert approved.status_code == 200, approved.text
        assert approved.json()["is_public"] is True
        assert approved.json()["email"] == "profile-reporter@example.com"

        profile = client.get("/api/reporters/hamid-news-reporter")
        assert profile.status_code == 200, profile.text
        public_payload = profile.json()
        assert public_payload["display_name"] == "خبرنگار نمونه"
        assert public_payload["article_count"] == 1
        assert [story["slug"] for story in public_payload["latest_articles"]] == ["profile-published-story"]
        assert "email" not in public_payload
        assert "user_id" not in public_payload
        assert "is_public" not in public_payload

        directory = client.get("/api/reporters")
        assert directory.status_code == 200
        assert directory.json()[0]["slug"] == "hamid-news-reporter"

        # Public article bylines must not expose the private staff UUID.
        public_article = client.get("/api/news/profile-published-story")
        assert public_article.status_code == 200, public_article.text
        article_payload = public_article.json()
        assert "author_user_id" not in article_payload
        assert article_payload["reporter"]["slug"] == "hamid-news-reporter"
        assert "user_id" not in article_payload["reporter"]
        assert "email" not in article_payload["reporter"]

        assert client.get("/api/reporters/manage", headers=reporter_headers).status_code == 403
        private_rows = client.get("/api/reporters/manage", headers=admin_headers)
        assert private_rows.status_code == 200
        assert private_rows.json()[0]["email"] == "profile-reporter@example.com"
    finally:
        app.dependency_overrides.clear()
        Base.metadata.drop_all(bind=engine)
        engine.dispose()


def test_public_reporter_profile_never_lists_drafts_or_inactive_accounts():
    client, engine, factory = setup_client()
    try:
        reporter_id, reporter_headers = register_user(
            client, factory, "profile-author@example.com", "a-long-author-password", "reporter"
        )
        seed_published_story(factory, reporter_id, "profile-published-story-two")
        with factory() as db:
            private_article = NewsArticle(
                slug="profile-private-draft",
                title="Private draft title",
                subtitle=None,
                summary="Private draft summary that must not appear.",
                body="Private draft body and source details.",
                category_id=None,
                author_user_id=reporter_id,
                status="draft",
                current_version_number=1,
                published_version_number=None,
                published_at=None,
            )
            db.add(private_article)
            profile = ReporterProfile(
                user_id=reporter_id,
                slug="profile-author",
                display_name="Profile Author",
                job_title="Reporter",
                expertise=["Networks"],
                biography="Public journalist biography.",
                image_url=None,
                is_public=True,
            )
            db.add(profile)
            db.commit()

        public = client.get("/api/reporters/profile-author")
        assert public.status_code == 200, public.text
        payload = public.json()
        assert payload["article_count"] == 1
        assert [story["slug"] for story in payload["latest_articles"]] == ["profile-published-story-two"]
        assert all("Private" not in story["title"] for story in payload["latest_articles"])

        with factory() as db:
            user = db.get(User, reporter_id)
            assert user is not None
            user.is_active = False
            db.commit()
        assert client.get("/api/reporters/profile-author").status_code == 404
        assert client.get("/api/reporters").json() == []
    finally:
        app.dependency_overrides.clear()
        Base.metadata.drop_all(bind=engine)
        engine.dispose()


def test_reporter_profile_slug_is_unique_and_self_service_cannot_republish_after_edit():
    client, engine, factory = setup_client()
    try:
        _, reporter_headers = register_user(
            client, factory, "profile-reporter-2@example.com", "a-long-reporter-password-2", "reporter"
        )
        _, other_headers = register_user(
            client, factory, "profile-reporter-3@example.com", "a-long-reporter-password-3", "reporter"
        )
        first = client.put(
            "/api/reporters/me",
            headers=reporter_headers,
            json={"slug": "same-report-slug", "display_name": "Reporter One"},
        )
        assert first.status_code == 200, first.text
        conflict = client.put(
            "/api/reporters/me",
            headers=other_headers,
            json={"slug": "same-report-slug", "display_name": "Reporter Two"},
        )
        assert conflict.status_code == 409, conflict.text

        first_id = client.get("/api/reporters/me", headers=reporter_headers).json()["slug"]
        with factory() as db:
            profile = db.scalar(select(ReporterProfile).where(ReporterProfile.slug == first_id))
            assert profile is not None
            profile.is_public = True
            db.commit()
        edited = client.put(
            "/api/reporters/me",
            headers=reporter_headers,
            json={"slug": "same-report-slug", "display_name": "Reporter One Updated"},
        )
        assert edited.status_code == 200, edited.text
        assert edited.json()["is_public"] is False
    finally:
        app.dependency_overrides.clear()
        Base.metadata.drop_all(bind=engine)
        engine.dispose()
