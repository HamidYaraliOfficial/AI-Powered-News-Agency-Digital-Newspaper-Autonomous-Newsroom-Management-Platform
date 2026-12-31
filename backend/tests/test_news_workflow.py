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


def create_role_user(client, session_factory, email, password, role):
    registered = client.post(
        "/api/auth/register",
        json={"email": email, "password": password},
    )
    assert registered.status_code == 201

    with session_factory() as db:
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


def create_workflow_users(client, session_factory):
    author_headers = create_role_user(
        client, session_factory,
        "section-author@example.com", "a-very-long-section-author-password", "section_editor",
    )
    reviewer_headers = create_role_user(
        client, session_factory,
        "reviewer@example.com", "a-very-long-reviewer-password", "section_editor",
    )
    publisher_headers = create_role_user(
        client, session_factory,
        "publisher@example.com", "a-very-long-publisher-password", "editor_in_chief",
    )
    return author_headers, reviewer_headers, publisher_headers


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


def attach_source(client, article_id, headers, slug="newsroom-briefing"):
    return client.post(
        f"/api/news/{article_id}/sources",
        headers=headers,
        json={
            "title": "Public test source",
            "url": f"https://example.com/{slug}",
            "source_type": "official",
            "note": "Synthetic source record for automated tests.",
        },
    )


def test_news_is_private_until_independently_approved_and_published():
    client, engine, session_factory = setup_client()
    try:
        author_headers, reviewer_headers, publisher_headers = create_workflow_users(client, session_factory)
        created = client.post("/api/news/drafts", json=draft_payload(), headers=author_headers)
        assert created.status_code == 201
        article = created.json()
        assert article["status"] == "draft"
        assert article["current_version_number"] == 1

        # Public routes never expose draft or submitted content.
        assert client.get("/api/news").status_code == 200
        assert client.get("/api/news").json() == []
        assert client.get("/api/news/versioned-newsroom-test").status_code == 404

        source = attach_source(client, article["id"], author_headers)
        assert source.status_code == 201

        submitted = client.post(f"/api/news/{article['id']}/submit", headers=author_headers)
        assert submitted.status_code == 200
        assert submitted.json()["status"] == "submitted"

        pending_queue = client.get(
            "/api/news/editorial/queue?status=submitted",
            headers=reviewer_headers,
        )
        assert pending_queue.status_code == 200
        assert [item["id"] for item in pending_queue.json()] == [article["id"]]

        # The author cannot approve their own submitted story.
        self_approval = client.post(
            f"/api/news/{article['id']}/decision",
            headers=author_headers,
            json={"decision": "approved", "note": "This must be rejected."},
        )
        assert self_approval.status_code == 403

        decision = client.post(
            f"/api/news/{article['id']}/decision",
            headers=reviewer_headers,
            json={"decision": "approved", "note": "Independently reviewed for the workflow test."},
        )
        assert decision.status_code == 200
        assert decision.json()["status"] == "approved"

        approved_queue = client.get(
            "/api/news/editorial/queue?status=approved",
            headers=reviewer_headers,
        )
        assert approved_queue.status_code == 200
        assert [item["id"] for item in approved_queue.json()] == [article["id"]]

        published = client.post(
            f"/api/news/{article['id']}/publish",
            headers=publisher_headers,
        )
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
            headers=author_headers,
            json={"title": "Attempt to mutate a published story"},
        )
        assert rejected_edit.status_code == 409
    finally:
        app.dependency_overrides.clear()
        Base.metadata.drop_all(bind=engine)
        engine.dispose()


def test_revision_creates_new_version_and_approval_is_independent():
    client, engine, session_factory = setup_client()
    try:
        author_headers, reviewer_headers, publisher_headers = create_workflow_users(client, session_factory)
        created = client.post(
            "/api/news/drafts",
            headers=author_headers,
            json=draft_payload("revision-flow-test"),
        )
        assert created.status_code == 201
        article_id = created.json()["id"]

        missing_source = client.post(f"/api/news/{article_id}/submit", headers=author_headers)
        assert missing_source.status_code == 409
        source = attach_source(client, article_id, author_headers, "revision-evidence")
        assert source.status_code == 201
        submitted = client.post(f"/api/news/{article_id}/submit", headers=author_headers)
        assert submitted.status_code == 200

        revision = client.post(
            f"/api/news/{article_id}/decision",
            headers=reviewer_headers,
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
            headers=author_headers,
            json={"body": revised_body, "edit_note": "Added requested context."},
        )
        assert updated.status_code == 200
        assert updated.json()["current_version_number"] == 2
        assert updated.json()["status"] == "draft"

        client.post(f"/api/news/{article_id}/submit", headers=author_headers)
        approved = client.post(
            f"/api/news/{article_id}/decision",
            headers=reviewer_headers,
            json={"decision": "approved", "note": "Version 2 independently approved."},
        )
        assert approved.status_code == 200

        published = client.post(
            f"/api/news/{article_id}/publish",
            headers=publisher_headers,
        )
        assert published.status_code == 200
        assert published.json()["published_version_number"] == 2

        detail = client.get("/api/news/revision-flow-test")
        assert detail.status_code == 200
        assert detail.json()["version_number"] == 2
        assert detail.json()["body"] == revised_body

        versions = client.get(f"/api/news/{article_id}/versions", headers=author_headers)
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



def test_editorial_detail_exposes_version_and_source_history_only_to_editors():
    client, engine, session_factory = setup_client()
    try:
        author_headers, reviewer_headers, publisher_headers = create_workflow_users(client, session_factory)
        created = client.post(
            "/api/news/drafts",
            headers=author_headers,
            json=draft_payload("editorial-detail-test"),
        )
        assert created.status_code == 201
        article_id = created.json()["id"]

        source = attach_source(client, article_id, author_headers, "editorial-review-evidence")
        assert source.status_code == 201

        reader_headers = create_role_user(
            client,
            session_factory,
            "editorial-reader@example.com",
            "a-very-long-editorial-reader-password",
            "reader",
        )
        denied = client.get(f"/api/news/{article_id}/editorial-detail", headers=reader_headers)
        assert denied.status_code == 403

        details = client.get(
            f"/api/news/{article_id}/editorial-detail",
            headers=reviewer_headers,
        )
        assert details.status_code == 200
        data = details.json()
        assert data["article"]["id"] == article_id
        assert data["versions"][0]["version_number"] == 1
        assert data["sources"][0]["title"] == "Public test source"
        assert data["sources"][0]["url"] == "https://example.com/editorial-review-evidence"
        assert data["approvals"] == []
    finally:
        app.dependency_overrides.clear()
        Base.metadata.drop_all(bind=engine)
        engine.dispose()
