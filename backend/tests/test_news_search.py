from datetime import datetime, timezone

from fastapi.testclient import TestClient
from sqlalchemy import create_engine, select
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app.database import get_db
from app.main import app
from app.models import Base, NewsArticle, NewsCategory, NewsTag, NewsVersion, ReporterProfile, User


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
            email="advanced-search-author@example.com",
            password_hash="not-used-by-advanced-search-test",
            role="reporter",
            email_verified=True,
            is_active=True,
        )
        editor = User(
            email="advanced-search-editor@example.com",
            password_hash="not-used-by-advanced-search-test",
            role="section_editor",
            email_verified=True,
            is_active=True,
        )
        category = NewsCategory(
            name="Technology",
            slug="advanced-technology",
            description="Technology reporting",
            display_order=1,
            is_active=True,
        )
        public_tag = NewsTag(name="Software Defined Networking", slug="sdn")
        private_tag = NewsTag(name="Embargoed Material", slug="embargoed")
        db.add_all([author, editor, category, public_tag, private_tag])
        db.flush()
        db.add(
            ReporterProfile(
                user_id=author.id,
                slug="advanced-search-reporter",
                display_name="Reporter Name",
                job_title="Technology Reporter",
                expertise=["technology", "networks"],
                is_public=True,
            )
        )

        fixtures = [
            {
                "slug": "quantum-network-analysis",
                "title": "Quantum Network Analysis",
                "summary": "A verified report about a quantum network research programme.",
                "content_type": "analysis",
                "status": "published",
                "published_at": datetime(2026, 6, 10, 10, 30, tzinfo=timezone.utc),
                "tags": [public_tag],
            },
            {
                "slug": "edge-computing-news",
                "title": "Edge Computing News",
                "summary": "A verified update about edge computing deployment.",
                "content_type": "news",
                "status": "published",
                "published_at": datetime(2026, 6, 24, 8, 0, tzinfo=timezone.utc),
                "tags": [],
            },
            {
                "slug": "draft-quantum-secret",
                "title": "Quantum Secret Draft",
                "summary": "A private draft must never appear in public search.",
                "content_type": "report",
                "status": "draft",
                "published_at": None,
                "tags": [private_tag],
            },
        ]

        for fixture in fixtures:
            article = NewsArticle(
                slug=fixture["slug"],
                title=fixture["title"],
                subtitle=None,
                summary=fixture["summary"],
                body="A sufficiently long test body containing editorial information.",
                category_id=category.id,
                author_user_id=author.id,
                status=fixture["status"],
                current_version_number=1,
                published_version_number=1 if fixture["published_at"] else None,
                published_at=fixture["published_at"],
            )
            db.add(article)
            db.flush()
            version = NewsVersion(
                article_id=article.id,
                version_number=1,
                title=fixture["title"],
                subtitle=None,
                summary=fixture["summary"],
                body="A sufficiently long test body containing editorial information.",
                content_type=fixture["content_type"],
                created_by_user_id=author.id,
            )
            version.tags = fixture["tags"]
            db.add(version)
        db.commit()
        return author.id, editor.id


def editor_headers(client, factory, editor_id):
    password = "an-advanced-search-editor-password"
    with factory() as db:
        editor = db.get(User, editor_id)
        assert editor is not None
        editor.password_hash = "$argon2id$v=19$m=65536,t=3,p=4$YWJjZGVmZ2hpamtsbW5vcA$test-hash-not-used"
        editor.role = "section_editor"
        db.commit()
    # Use the normal registration/login flow; the seeded account is changed to a known hash in a dedicated API test below.
    registered = client.post(
        "/api/auth/register",
        json={"email": "manage-search-user@example.com", "password": password},
    )
    assert registered.status_code == 201
    with factory() as db:
        user = db.scalar(select(User).where(User.email == "manage-search-user@example.com"))
        assert user is not None
        user.role = "section_editor"
        db.commit()
    login = client.post("/api/auth/login", json={"email": "manage-search-user@example.com", "password": password})
    assert login.status_code == 200
    return {"Authorization": f"Bearer {login.json()['access_token']}"}


def test_public_search_supports_author_content_type_tags_date_and_sort():
    client, engine, factory = setup_client()
    try:
        author_id, editor_id = seed_news(factory)

        public_author_filter = client.get(
            "/api/news/search",
            params={"author_slug": "advanced-search-reporter", "content_type": "analysis"},
        )
        assert public_author_filter.status_code == 200, public_author_filter.text
        assert public_author_filter.json()["total"] == 1
        assert public_author_filter.json()["items"][0]["slug"] == "quantum-network-analysis"

        unknown_author = client.get("/api/news/search?author_slug=not-a-public-reporter")
        assert unknown_author.status_code == 404

        with factory() as db:
            private_author = User(
                email="private-search-author@example.com",
                password_hash="not-used",
                role="reporter",
                is_active=True,
            )
            db.add(private_author)
            db.flush()
            db.add(
                ReporterProfile(
                    user_id=private_author.id,
                    slug="private-reporter-profile",
                    display_name="Private Reporter",
                    is_public=False,
                )
            )
            db.commit()
        private_author_search = client.get("/api/news/search?author_slug=private-reporter-profile")
        assert private_author_search.status_code == 404
        assert "Private Reporter" not in private_author_search.text
        assert "private-search-author@example.com" not in private_author_search.text

        ambiguous_author = client.get(
            "/api/news/search",
            params={"author_id": author_id, "author_slug": "advanced-search-reporter"},
        )
        assert ambiguous_author.status_code == 422

        filtered = client.get(
            "/api/news/search",
            params={
                "author_id": author_id,
                "content_type": "analysis",
                "tag": "sdn",
                "from_date": "2026-06-01",
                "to_date": "2026-06-20",
            },
        )
        assert filtered.status_code == 200, filtered.text
        payload = filtered.json()
        assert payload["total"] == 1
        assert payload["items"][0]["slug"] == "quantum-network-analysis"
        assert payload["items"][0]["content_type"] == "analysis"
        # The author filter is applied server-side; internal staff identifiers stay out of public JSON.
        assert "author_user_id" not in payload["items"][0]
        assert payload["items"][0]["tags"][0]["slug"] == "sdn"

        public_tags = client.get("/api/news/tags")
        assert public_tags.status_code == 200
        assert [tag["slug"] for tag in public_tags.json()] == ["sdn"]

        public_suggestion = client.get("/api/news/search/suggestions?q=Quantum")
        assert public_suggestion.status_code == 200
        assert public_suggestion.json()[0]["slug"] == "quantum-network-analysis"

        sorted_titles = client.get("/api/news/search?sort_by=title&sort_order=asc&page_size=10")
        assert sorted_titles.status_code == 200
        assert [item["title"] for item in sorted_titles.json()["items"]] == [
            "Edge Computing News", "Quantum Network Analysis"
        ]

        typo = client.get("/api/news/search?q=quantm")
        assert typo.status_code == 200
        assert typo.json()["total"] == 0
        assert "quantum" in typo.json()["suggestions"]

        # An unpublished draft and its embargoed tag are not exposed through public search or tag discovery.
        private = client.get("/api/news/search?q=Secret")
        assert private.status_code == 200
        assert private.json()["total"] == 0
        assert all(tag["slug"] != "embargoed" for tag in public_tags.json())

    finally:
        app.dependency_overrides.clear()
        Base.metadata.drop_all(bind=engine)
        engine.dispose()


def test_newsroom_search_can_filter_internal_status_but_is_role_protected():
    client, engine, factory = setup_client()
    try:
        author_id, editor_id = seed_news(factory)
        headers = editor_headers(client, factory, editor_id)

        drafts = client.get("/api/news/search/manage?status_filter=draft", headers=headers)
        assert drafts.status_code == 200, drafts.text
        assert drafts.json()["total"] == 1
        assert drafts.json()["items"][0]["slug"] == "draft-quantum-secret"
        assert drafts.json()["items"][0]["status"] == "draft"

        invalid_status = client.get("/api/news/search/manage?status_filter=anything", headers=headers)
        assert invalid_status.status_code == 422

        public = client.get("/api/news/search")
        assert public.status_code == 200
        assert all(item["slug"] != "draft-quantum-secret" for item in public.json()["items"])

        reader_registration = client.post(
            "/api/auth/register",
            json={"email": "advanced-search-reader@example.com", "password": "a-reader-password-1234"},
        )
        assert reader_registration.status_code == 201
        login = client.post(
            "/api/auth/login",
            json={"email": "advanced-search-reader@example.com", "password": "a-reader-password-1234"},
        )
        assert login.status_code == 200
        reader = {"Authorization": f"Bearer {login.json()['access_token']}"}
        denied = client.get("/api/news/search/manage", headers=reader)
        assert denied.status_code == 403
    finally:
        app.dependency_overrides.clear()
        Base.metadata.drop_all(bind=engine)
        engine.dispose()


def test_draft_tag_and_content_type_metadata_is_copied_to_new_versions():
    client, engine, factory = setup_client()
    try:
        password = "a-long-reporter-password-for-search-tests"
        assert client.post(
            "/api/auth/register",
            json={"email": "metadata-reporter@example.com", "password": password},
        ).status_code == 201
        with factory() as db:
            user = db.scalar(select(User).where(User.email == "metadata-reporter@example.com"))
            assert user is not None
            user.role = "reporter"
            db.commit()
        login = client.post("/api/auth/login", json={"email": "metadata-reporter@example.com", "password": password})
        assert login.status_code == 200
        headers = {"Authorization": f"Bearer {login.json()['access_token']}"}

        created = client.post(
            "/api/news/drafts",
            headers=headers,
            json={
                "slug": "metadata-versioning-test",
                "title": "A sufficiently long article title",
                "summary": "A sufficiently long editorial summary for the metadata test.",
                "body": "A sufficiently long body for a draft version with metadata and tags.",
                "content_type": "investigative",
                "tags": [{"name": "Network Security", "slug": "network-security"}],
            },
        )
        assert created.status_code == 201, created.text
        assert created.json()["content_type"] == "investigative"
        assert created.json()["tags"][0]["slug"] == "network-security"

        updated = client.patch(
            "/api/news/" + created.json()["id"],
            headers=headers,
            json={
                "title": "An updated sufficiently long article title",
                "edit_note": "Update copy while preserving metadata",
            },
        )
        assert updated.status_code == 200, updated.text
        assert updated.json()["content_type"] == "investigative"
        assert updated.json()["tags"][0]["slug"] == "network-security"

        cleared = client.patch(
            "/api/news/" + created.json()["id"],
            headers=headers,
            json={"tags": [], "content_type": "report"},
        )
        assert cleared.status_code == 200, cleared.text
        assert cleared.json()["content_type"] == "report"
        assert cleared.json()["tags"] == []
    finally:
        app.dependency_overrides.clear()
        Base.metadata.drop_all(bind=engine)
        engine.dispose()


def test_related_news_ranks_shared_tags_and_excludes_private_or_superseded_content():
    client, engine, factory = setup_client()
    try:
        author_id, _ = seed_news(factory)
        with factory() as db:
            category = db.scalar(select(NewsCategory).where(NewsCategory.slug == "advanced-technology"))
            tag = db.scalar(select(NewsTag).where(NewsTag.slug == "sdn"))
            assert category is not None
            assert tag is not None
            article = NewsArticle(
                slug="quantum-network-related",
                title="A second published network analysis",
                subtitle=None,
                summary="A related public analysis sharing the network research topic.",
                body="A sufficiently long public article body for the related story API integration test.",
                category_id=category.id,
                author_user_id=author_id,
                status="published",
                current_version_number=1,
                published_version_number=1,
                published_at=datetime(2026, 6, 28, 12, 0, tzinfo=timezone.utc),
            )
            db.add(article)
            db.flush()
            version = NewsVersion(
                article_id=article.id,
                version_number=1,
                title=article.title,
                subtitle=None,
                summary=article.summary,
                body=article.body,
                content_type="analysis",
                created_by_user_id=author_id,
                created_at=datetime(2026, 6, 28, 12, 0, tzinfo=timezone.utc),
            )
            version.tags = [tag]
            db.add(version)
            db.commit()

        related = client.get("/api/news/quantum-network-analysis/related")
        assert related.status_code == 200, related.text
        items = related.json()
        assert items
        assert items[0]["slug"] == "quantum-network-related"
        assert all(item["slug"] != "quantum-network-analysis" for item in items)
        assert all(item["slug"] != "draft-quantum-secret" for item in items)
        assert items[0]["tags"][0]["slug"] == "sdn"
        assert "author_user_id" not in items[0]
        assert "author_email" not in items[0]

        limited = client.get("/api/news/quantum-network-analysis/related?limit=1")
        assert limited.status_code == 200
        assert len(limited.json()) == 1

        draft_source = client.get("/api/news/draft-quantum-secret/related")
        assert draft_source.status_code == 404
    finally:
        app.dependency_overrides.clear()
        Base.metadata.drop_all(bind=engine)
        engine.dispose()
