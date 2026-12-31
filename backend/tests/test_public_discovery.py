from datetime import datetime, timezone

from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app.database import get_db
from app.main import app
from app.models import Base, NewsArticle, NewsCategory, NewsVersion, User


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


def seed_news(factory):
    with factory() as db:
        author = User(
            email="public-discovery-author@example.com",
            password_hash="not-used-by-public-discovery-test",
            role="reporter",
            email_verified=True,
            is_active=True,
        )
        category = NewsCategory(
            name="Technology",
            slug="technology",
            description="Technology reporting",
            display_order=1,
            is_active=True,
        )
        db.add_all([author, category])
        db.flush()

        fixtures = [
            {
                "slug": "quantum-network-lab",
                "title": "Quantum Network Laboratory Opens",
                "subtitle": "A verified public example",
                "summary": "A technology laboratory opened a new research facility.",
                "body": "The public article body discusses quantum network research and laboratory safety.",
                "status": "published",
                "published_at": datetime(2026, 6, 10, 10, 30, tzinfo=timezone.utc),
                "category_id": category.id,
                "version": 1,
            },
            {
                "slug": "edge-computing-study",
                "title": "Edge Computing Research Study",
                "subtitle": None,
                "summary": "A new study explores edge computing in public networks.",
                "body": "Researchers describe a synthetic test of edge infrastructure.",
                "status": "published",
                "published_at": datetime(2026, 6, 24, 8, 0, tzinfo=timezone.utc),
                "category_id": category.id,
                "version": 1,
            },
            {
                "slug": "open-data-report",
                "title": "Open Data Annual Report",
                "subtitle": None,
                "summary": "A public annual report describes data governance.",
                "body": "The annual report includes governance process descriptions.",
                "status": "published",
                "published_at": datetime(2025, 12, 31, 12, 0, tzinfo=timezone.utc),
                "category_id": None,
                "version": 1,
            },
            {
                "slug": "draft-secret-article",
                "title": "Unpublished Secret Draft",
                "subtitle": None,
                "summary": "This unpublished draft must never appear in search results.",
                "body": "DRAFT_ONLY_MARKER source material that must not be public.",
                "status": "draft",
                "published_at": None,
                "category_id": category.id,
                "version": 1,
            },
            {
                "slug": "correction-still-in-review",
                "title": "Corrected Article Draft",
                "subtitle": None,
                "summary": "The old public version remains current while this correction is reviewed.",
                "body": "CORRECTION_PRIVATE_MARKER must not appear in public search.",
                "status": "correction_submitted",
                "published_at": datetime(2026, 5, 1, 10, 0, tzinfo=timezone.utc),
                "category_id": category.id,
                "version": 2,
                "published_version": 1,
                "public_title": "Older Published Version",
                "public_summary": "This is the actual public version while the correction is in review.",
                "public_body": "Public body for the previous approved version.",
            },
        ]

        for fixture in fixtures:
            published_version = fixture.get("published_version", fixture["version"])
            article = NewsArticle(
                slug=fixture["slug"],
                title=fixture["title"],
                subtitle=fixture["subtitle"],
                summary=fixture["summary"],
                body=fixture["body"],
                category_id=fixture["category_id"],
                author_user_id=author.id,
                status=fixture["status"],
                current_version_number=fixture["version"],
                published_version_number=published_version if fixture["published_at"] else None,
                published_at=fixture["published_at"],
            )
            db.add(article)
            db.flush()
            version_number = fixture.get("published_version", fixture["version"])
            if version_number == 1 and "public_title" in fixture:
                version = NewsVersion(
                    article_id=article.id,
                    version_number=1,
                    title=fixture["public_title"],
                    subtitle=None,
                    summary=fixture["public_summary"],
                    body=fixture["public_body"],
                    created_by_user_id=author.id,
                )
                correction = NewsVersion(
                    article_id=article.id,
                    version_number=2,
                    title=fixture["title"],
                    subtitle=fixture["subtitle"],
                    summary=fixture["summary"],
                    body=fixture["body"],
                    created_by_user_id=author.id,
                )
                db.add_all([version, correction])
            else:
                db.add(
                    NewsVersion(
                        article_id=article.id,
                        version_number=fixture["version"],
                        title=fixture["title"],
                        subtitle=fixture["subtitle"],
                        summary=fixture["summary"],
                        body=fixture["body"],
                        created_by_user_id=author.id,
                    )
                )
        db.commit()


def test_public_search_returns_only_public_published_version_and_paginates():
    client, engine, factory = setup_client()
    try:
        seed_news(factory)

        response = client.get("/api/news/search?q=network&page=1&page_size=1")
        assert response.status_code == 200, response.text
        payload = response.json()
        assert payload["total"] == 2
        assert payload["page"] == 1
        assert payload["page_size"] == 1
        assert payload["page_count"] == 2
        assert len(payload["items"]) == 1
        assert payload["items"][0]["slug"] == "edge-computing-study"

        next_page = client.get("/api/news/search?q=network&page=2&page_size=1")
        assert next_page.status_code == 200
        assert next_page.json()["items"][0]["slug"] == "quantum-network-lab"

        # Correction content is not returned before the corrected version is published.
        correction = client.get("/api/news/correction-still-in-review")
        assert correction.status_code == 200
        assert correction.json()["version_number"] == 1
        assert correction.json()["title"] == "Older Published Version"

        leaked = client.get("/api/news/search?q=CORRECTION_PRIVATE_MARKER")
        assert leaked.status_code == 200
        assert leaked.json()["total"] == 0

        unpublished = client.get("/api/news/search?q=DRAFT_ONLY_MARKER")
        assert unpublished.status_code == 200
        assert unpublished.json()["total"] == 0
    finally:
        app.dependency_overrides.clear()
        Base.metadata.drop_all(bind=engine)
        engine.dispose()


def test_public_search_filters_by_category_and_calendar_month():
    client, engine, factory = setup_client()
    try:
        seed_news(factory)

        response = client.get(
            "/api/news/search?category=technology&year=2026&month=6&page_size=10"
        )
        assert response.status_code == 200
        assert response.json()["total"] == 2
        assert {item["slug"] for item in response.json()["items"]} == {
            "quantum-network-lab",
            "edge-computing-study",
        }

        no_month_without_year = client.get("/api/news/search?month=6")
        assert no_month_without_year.status_code == 422

        invalid_category = client.get("/api/news/search?category=missing-category")
        assert invalid_category.status_code == 404
    finally:
        app.dependency_overrides.clear()
        Base.metadata.drop_all(bind=engine)
        engine.dispose()


def test_public_archive_groups_only_published_versions_by_year_and_month():
    client, engine, factory = setup_client()
    try:
        seed_news(factory)

        response = client.get("/api/news/archive")
        assert response.status_code == 200
        assert response.json() == [
            {"year": 2026, "month": 6, "article_count": 2},
            {"year": 2025, "month": 12, "article_count": 1},
            {"year": 2026, "month": 5, "article_count": 1},
        ] or response.json() == [
            {"year": 2026, "month": 6, "article_count": 2},
            {"year": 2026, "month": 5, "article_count": 1},
            {"year": 2025, "month": 12, "article_count": 1},
        ]

        year = client.get("/api/news/archive?year=2026")
        assert year.status_code == 200
        assert year.json() == [
            {"year": 2026, "month": 6, "article_count": 2},
            {"year": 2026, "month": 5, "article_count": 1},
        ]
    finally:
        app.dependency_overrides.clear()
        Base.metadata.drop_all(bind=engine)
        engine.dispose()


def test_public_category_list_exposes_only_active_categories():
    client, engine, factory = setup_client()
    try:
        seed_news(factory)
        with factory() as db:
            db.add(
                NewsCategory(
                    name="Hidden",
                    slug="hidden",
                    description=None,
                    display_order=100,
                    is_active=False,
                )
            )
            db.commit()

        response = client.get("/api/news/categories")
        assert response.status_code == 200
        assert [item["slug"] for item in response.json()] == ["technology"]
    finally:
        app.dependency_overrides.clear()
        Base.metadata.drop_all(bind=engine)
        engine.dispose()



def test_feed_and_sitemap_endpoints_return_compact_public_metadata_only():
    client, engine, factory = setup_client()
    try:
        seed_news(factory)

        feed = client.get("/api/news/feed?limit=20")
        assert feed.status_code == 200
        items = feed.json()
        assert len(items) == 4
        assert all("body" not in item for item in items)
        assert all("author_user_id" not in item for item in items)
        assert {item["slug"] for item in items} == {
            "quantum-network-lab",
            "edge-computing-study",
            "open-data-report",
            "correction-still-in-review",
        }
        correction = next(item for item in items if item["slug"] == "correction-still-in-review")
        assert correction["title"] == "Older Published Version"
        assert correction["version_number"] == 1

        first = client.get("/api/news/sitemap?offset=0&limit=2")
        second = client.get("/api/news/sitemap?offset=2&limit=2")
        assert first.status_code == 200 and second.status_code == 200
        sitemap_slugs = {item["slug"] for item in first.json() + second.json()}
        assert sitemap_slugs == {
            "quantum-network-lab",
            "edge-computing-study",
            "open-data-report",
            "correction-still-in-review",
        }
        assert all("body" not in item for item in first.json() + second.json())
        assert "draft-secret-article" not in sitemap_slugs
    finally:
        app.dependency_overrides.clear()
        Base.metadata.drop_all(bind=engine)
        engine.dispose()
