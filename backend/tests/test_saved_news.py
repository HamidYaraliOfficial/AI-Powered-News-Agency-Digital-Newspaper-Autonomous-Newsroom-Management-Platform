from datetime import datetime, timezone

from fastapi.testclient import TestClient
from sqlalchemy import create_engine, select, func
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app.database import get_db
from app.main import app
from app.models import (
    AuditEvent,
    Base,
    NewsArticle,
    NewsVersion,
    User,
    UserSavedArticle,
)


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


def create_user(client, factory, email, password, role="reader"):
    response = client.post(
        "/api/auth/register",
        json={"email": email, "password": password},
    )
    assert response.status_code == 201, response.text
    with factory() as db:
        user = db.scalar(select(User).where(User.email == email))
        assert user is not None
        user.role = role
        db.commit()
    login = client.post(
        "/api/auth/login",
        json={"email": email, "password": password},
    )
    assert login.status_code == 200, login.text
    return {"Authorization": "Bearer " + login.json()["access_token"]}


def seed_published_article(factory, *, slug, status="published", with_correction=False):
    with factory() as db:
        author = User(
            email=f"{slug}-author@example.com",
            password_hash="test-hash-not-used",
            role="reporter",
            is_active=True,
            email_verified=True,
        )
        db.add(author)
        db.flush()

        old_public = NewsVersion(
            article_id="temp",
            version_number=1,
            title="Public Version of Saved Story",
            subtitle="The public subtitle",
            summary="The public summary is available to authenticated saved-news readers.",
            body="The public article body is not returned by the saved-news list endpoint.",
            edit_note=None,
            created_by_user_id=author.id,
        )
        article = NewsArticle(
            slug=slug,
            title="Mutable working title",
            subtitle="Current working subtitle",
            summary="Current working summary.",
            body="Current working draft body.",
            category_id=None,
            author_user_id=author.id,
            status=status,
            current_version_number=2 if with_correction else 1,
            published_version_number=1,
            published_at=datetime(2026, 6, 10, 10, 30, tzinfo=timezone.utc),
        )
        db.add(article)
        db.flush()
        old_public.article_id = article.id
        db.add(old_public)
        if with_correction:
            db.add(
                NewsVersion(
                    article_id=article.id,
                    version_number=2,
                    title="Unpublished correction draft",
                    subtitle=None,
                    summary="Private correction summary.",
                    body="PRIVATE_CORRECTION_BODY",
                    edit_note="Correction awaiting approval.",
                    created_by_user_id=author.id,
                )
            )
        db.commit()
        return article.id


def test_saved_news_is_private_idempotent_and_removable():
    client, engine, factory = setup_client()
    try:
        reader1 = create_user(
            client, factory,
            "saved-reader-one@example.com",
            "a-very-long-saved-reader-one-password",
        )
        reader2 = create_user(
            client, factory,
            "saved-reader-two@example.com",
            "a-very-long-saved-reader-two-password",
        )
        article_id = seed_published_article(factory, slug="saved-public-story")

        assert client.get("/api/account/saved-news", headers=reader1).json() == []
        status_before = client.get(
            "/api/account/saved-news/saved-public-story/status",
            headers=reader1,
        )
        assert status_before.status_code == 200
        assert status_before.json()["saved"] is False

        saved = client.post(
            "/api/account/saved-news/saved-public-story",
            headers=reader1,
        )
        assert saved.status_code == 200, saved.text
        assert saved.json()["saved"] is True

        # POST is idempotent and does not create duplicate bookmarks.
        duplicate = client.post(
            "/api/account/saved-news/saved-public-story",
            headers=reader1,
        )
        assert duplicate.status_code == 200
        assert duplicate.json()["saved"] is True

        own_list = client.get("/api/account/saved-news", headers=reader1)
        assert own_list.status_code == 200
        assert len(own_list.json()) == 1
        item = own_list.json()[0]
        assert item["slug"] == "saved-public-story"
        assert item["title"] == "Public Version of Saved Story"
        assert item["version_number"] == 1
        assert "body" not in item
        assert "author_user_id" not in item

        # Another account cannot enumerate or infer this user's saved stories.
        other_list = client.get("/api/account/saved-news", headers=reader2)
        assert other_list.status_code == 200
        assert other_list.json() == []
        other_status = client.get(
            "/api/account/saved-news/saved-public-story/status",
            headers=reader2,
        )
        assert other_status.json()["saved"] is False

        removed = client.delete(
            "/api/account/saved-news/saved-public-story",
            headers=reader1,
        )
        assert removed.status_code == 200
        assert removed.json()["saved"] is False
        assert client.get("/api/account/saved-news", headers=reader1).json() == []

        with factory() as db:
            total = db.scalar(
                select(func.count(UserSavedArticle.id)).where(
                    UserSavedArticle.user_id
                    == db.scalar(select(User.id).where(User.email == "saved-reader-one@example.com"))
                )
            )
            assert total == 0
            saved_events = db.scalars(
                select(AuditEvent).where(
                    AuditEvent.resource_id == article_id,
                    AuditEvent.action.in_(("reader.article_saved", "reader.article_unsaved")),
                )
            ).all()
            assert [event.action for event in saved_events] == [
                "reader.article_saved",
                "reader.article_unsaved",
            ]
    finally:
        app.dependency_overrides.clear()
        Base.metadata.drop_all(bind=engine)
        engine.dispose()


def test_saved_news_uses_last_public_version_during_correction_review():
    client, engine, factory = setup_client()
    try:
        reader = create_user(
            client, factory,
            "saved-correction-reader@example.com",
            "a-very-long-saved-correction-reader-password",
        )
        seed_published_article(
            factory,
            slug="saved-correction-story",
            status="correction_submitted",
            with_correction=True,
        )

        saved = client.post(
            "/api/account/saved-news/saved-correction-story",
            headers=reader,
        )
        assert saved.status_code == 200
        listing = client.get("/api/account/saved-news", headers=reader)
        assert listing.status_code == 200
        item = listing.json()[0]
        assert item["version_number"] == 1
        assert item["title"] == "Public Version of Saved Story"
        assert "PRIVATE_CORRECTION_BODY" not in listing.text
    finally:
        app.dependency_overrides.clear()
        Base.metadata.drop_all(bind=engine)
        engine.dispose()


def test_saved_news_disappears_when_article_is_unpublished_but_can_be_removed():
    client, engine, factory = setup_client()
    try:
        reader = create_user(
            client, factory,
            "saved-unpublish-reader@example.com",
            "a-very-long-saved-unpublish-reader-password",
        )
        article_id = seed_published_article(factory, slug="saved-unpublished-story")
        assert client.post(
            "/api/account/saved-news/saved-unpublished-story",
            headers=reader,
        ).status_code == 200

        with factory() as db:
            article = db.get(NewsArticle, article_id)
            article.status = "unpublished"
            db.commit()

        assert client.get("/api/account/saved-news", headers=reader).json() == []
        status_response = client.get(
            "/api/account/saved-news/saved-unpublished-story/status",
            headers=reader,
        )
        assert status_response.status_code == 200
        assert status_response.json()["saved"] is False

        deleted = client.delete(
            "/api/account/saved-news/saved-unpublished-story",
            headers=reader,
        )
        assert deleted.status_code == 200
        assert deleted.json()["saved"] is False
    finally:
        app.dependency_overrides.clear()
        Base.metadata.drop_all(bind=engine)
        engine.dispose()


def test_saved_news_requires_authentication_and_rejects_non_public_articles():
    client, engine, factory = setup_client()
    try:
        article_id = seed_published_article(
            factory,
            slug="unpublished-do-not-save",
            status="draft",
        )

        unauthorized = client.get("/api/account/saved-news")
        assert unauthorized.status_code in {401, 403}

        reader = create_user(
            client, factory,
            "saved-private-reader@example.com",
            "a-very-long-saved-private-reader-password",
        )
        denied = client.post(
            "/api/account/saved-news/unpublished-do-not-save",
            headers=reader,
        )
        assert denied.status_code == 404
        assert client.get("/api/account/saved-news", headers=reader).json() == []
        with factory() as db:
            assert db.scalars(select(UserSavedArticle)).all() == []
    finally:
        app.dependency_overrides.clear()
        Base.metadata.drop_all(bind=engine)
        engine.dispose()
