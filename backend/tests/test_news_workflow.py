from fastapi.testclient import TestClient
from sqlalchemy import create_engine, select
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app.database import get_db
from app.main import app
from app.models import Base, User


def setup_client():
    engine = create_engine(
        "sqlite://",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    TestingSessionLocal = sessionmaker(bind=engine, autoflush=False, autocommit=False)
    Base.metadata.create_all(bind=engine)

    def override_get_db():
        db = TestingSessionLocal()
        try:
            yield db
        finally:
            db.close()

    app.dependency_overrides[get_db] = override_get_db
    return TestClient(app), engine, TestingSessionLocal


def create_super_admin(client, session_factory):
    registered = client.post(
        "/api/auth/register",
        json={"email": "editor@example.com", "password": "a-very-long-editor-password"},
    )
    assert registered.status_code == 201
    with session_factory() as db:
        user = db.scalar(select(User).where(User.email == "editor@example.com"))
        assert user is not None
        user.role = "super_admin"
        db.commit()

    login = client.post(
        "/api/auth/login",
        json={"email": "editor@example.com", "password": "a-very-long-editor-password"},
    )
    assert login.status_code == 200
    return {"Authorization": f"Bearer {login.json()['access_token']}"}


def draft_payload(slug="versioned-newsroom-test"):
    return {
        "slug": slug,
        "title": "A Versioned Newsroom Development Report",
        "subtitle": "A test of editorial approval integrity",
        "summary": "A deliberately synthetic summary used to verify editorial state transitions in an automated test.",
        "body": (
            "This is fictional test content, not a real news report. "
            "The text exists only to validate version control and publication gates."
        ),
        "edit_note": "Initial test draft",
    }


def test_news_is_private_until_current_version_is_approved_and_published():
    client, engine, session_factory = setup_client()
    try:
        headers = create_super_admin(client, session_factory)
        created = client.post("/api/news/drafts", json=draft_payload(), headers=headers)
        assert created.status_code == 201
        article = created.json()
        assert article["status"] == "draft"
        assert article["current_version_number"] == 1

        # Public routes never expose draft or submitted content.
        assert client.get("/api/news").status_code == 200
        assert client.get("/api/news").json() == []
        assert client.get("/api/news/versioned-newsroom-test").status_code == 404

        source = client.post(
            f"/api/news/{article['id']}/sources",
            headers=headers,
            json={
                "title": "Public test source",
                "url": "https://example.com/newsroom-briefing",
                "source_type": "official",
                "note": "Synthetic source record for automated tests.",
            },
        )
        assert source.status_code == 201

        submitted = client.post(f"/api/news/{article['id']}/submit", headers=headers)
        assert submitted.status_code == 200
        assert submitted.json()["status"] == "submitted"
        pending_queue = client.get("/api/news/editorial/queue?status=submitted", headers=headers)
        assert pending_queue.status_code == 200
        assert [item["id"] for item in pending_queue.json()] == [article["id"]]

        decision = client.post(
            f"/api/news/{article['id']}/decision",
            headers=headers,
            json={"decision": "approved", "note": "Approved for the workflow test."},
        )
        assert decision.status_code == 200
        assert decision.json()["status"] == "approved"
        approved_queue = client.get("/api/news/editorial/queue?status=approved", headers=headers)
        assert approved_queue.status_code == 200
        assert [item["id"] for item in approved_queue.json()] == [article["id"]]

        published = client.post(f"/api/news/{article['id']}/publish", headers=headers)
        assert published.status_code == 200
        assert published.json()["status"] == "published"

        public_list = client.get("/api/news")
        assert public_list.status_code == 200
        assert len(public_list.json()) == 1
        assert public_list.json()[0]["version_number"] == 1

        public_detail = client.get("/api/news/versioned-newsroom-test")
        assert public_detail.status_code == 200
        assert public_detail.json()["title"] == article["title"]

        # A published story cannot be modified through the draft endpoint.
        rejected_edit = client.patch(
            f"/api/news/{article['id']}",
            headers=headers,
            json={"title": "Attempt to mutate a published story"},
        )
        assert rejected_edit.status_code == 409
    finally:
        app.dependency_overrides.clear()
        Base.metadata.drop_all(bind=engine)
        engine.dispose()


def test_revision_creates_new_version_and_old_decision_cannot_publish_it():
    client, engine, session_factory = setup_client()
    try:
        headers = create_super_admin(client, session_factory)
        created = client.post(
            "/api/news/drafts",
            headers=headers,
            json=draft_payload("revision-flow-test"),
        )
        assert created.status_code == 201
        article_id = created.json()["id"]

        missing_source = client.post(f"/api/news/{article_id}/submit", headers=headers)
        assert missing_source.status_code == 409
        source = client.post(
            f"/api/news/{article_id}/sources",
            headers=headers,
            json={
                "title": "Revision test source",
                "url": "https://example.com/revision-evidence",
                "source_type": "official",
            },
        )
        assert source.status_code == 201
        submitted = client.post(f"/api/news/{article_id}/submit", headers=headers)
        assert submitted.status_code == 200

        revision = client.post(
            f"/api/news/{article_id}/decision",
            headers=headers,
            json={"decision": "revision_required", "note": "Add the missing context."},
        )
        assert revision.status_code == 200
        assert revision.json()["status"] == "revision_required"

        revised_body = (
            "This second version is also synthetic test content. "
            "It verifies that a material edit creates a new version."
        )
        updated = client.patch(
            f"/api/news/{article_id}",
            headers=headers,
            json={"body": revised_body, "edit_note": "Added requested context."},
        )
        assert updated.status_code == 200
        assert updated.json()["current_version_number"] == 2
        assert updated.json()["status"] == "draft"

        client.post(f"/api/news/{article_id}/submit", headers=headers)
        approved = client.post(
            f"/api/news/{article_id}/decision",
            headers=headers,
            json={"decision": "approved", "note": "Version 2 is approved."},
        )
        assert approved.status_code == 200

        published = client.post(f"/api/news/{article_id}/publish", headers=headers)
        assert published.status_code == 200
        assert published.json()["published_version_number"] == 2

        detail = client.get("/api/news/revision-flow-test")
        assert detail.status_code == 200
        assert detail.json()["version_number"] == 2
        assert detail.json()["body"] == revised_body

        versions = client.get(f"/api/news/{article_id}/versions", headers=headers)
        assert versions.status_code == 200
        assert [version["version_number"] for version in versions.json()] == [1, 2]
    finally:
        app.dependency_overrides.clear()
        Base.metadata.drop_all(bind=engine)
        engine.dispose()


def test_reader_cannot_create_editorial_drafts():
    client, engine, session_factory = setup_client()
    try:
        client.post(
            "/api/auth/register",
            json={"email": "reader@example.com", "password": "a-very-long-reader-password"},
        )
        login = client.post(
            "/api/auth/login",
            json={"email": "reader@example.com", "password": "a-very-long-reader-password"},
        )
        headers = {"Authorization": f"Bearer {login.json()['access_token']}"}
        response = client.post(
            "/api/news/drafts",
            headers=headers,
            json=draft_payload("reader-cannot-publish"),
        )
        assert response.status_code == 403
    finally:
        app.dependency_overrides.clear()
        Base.metadata.drop_all(bind=engine)
        engine.dispose()
