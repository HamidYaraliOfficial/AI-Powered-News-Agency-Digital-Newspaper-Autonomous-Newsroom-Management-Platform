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
    fact_checker_headers = create_role_user(
        client, session_factory,
        "fact-checker@example.com", "a-very-long-fact-checker-password", "fact_checker",
    )
    legal_reviewer_headers = create_role_user(
        client, session_factory,
        "legal-reviewer@example.com", "a-very-long-legal-reviewer-password", "legal_reviewer",
    )
    return author_headers, reviewer_headers, publisher_headers, fact_checker_headers, legal_reviewer_headers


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


def add_fact_check(client, article_id, headers, decision="verified", suffix="fact-check"):
    return client.post(
        f"/api/news/{article_id}/fact-check",
        headers=headers,
        json={
            "decision": decision,
            "evidence_items": [
                {
                    "claim": "This synthetic article describes a fictional newsroom development.",
                    "source_title": "Independent synthetic test reference",
                    "source_url": f"https://evidence.example.com/{suffix}",
                    "finding": "The evidence item is present to exercise the version-bound fact-check contract.",
                    "excerpt": "Synthetic evidence excerpt for automated testing.",
                }
            ],
            "note": "Synthetic fact-check note; it does not attest to any real-world reporting.",
        },
    )


def add_legal_review(client, article_id, headers, decision="cleared", areas=None):
    return client.post(
        f"/api/news/{article_id}/legal-review",
        headers=headers,
        json={
            "decision": decision,
            "areas_reviewed": areas or ["privacy", "defamation"],
            "rationale": "Synthetic legal review rationale for the automated publication gate test.",
        },
    )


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
        author_headers, reviewer_headers, publisher_headers, fact_checker_headers, legal_reviewer_headers = create_workflow_users(client, session_factory)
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

        self_fact_check = add_fact_check(
            client, article["id"], author_headers, suffix="self-fact-check"
        )
        assert self_fact_check.status_code == 403

        fact_check = add_fact_check(
            client, article["id"], fact_checker_headers, suffix="routine-fact-check"
        )
        assert fact_check.status_code == 201
        assert fact_check.json()["decision"] == "verified"
        assert fact_check.json()["version_number"] == 1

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
        author_headers, reviewer_headers, publisher_headers, fact_checker_headers, legal_reviewer_headers = create_workflow_users(client, session_factory)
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

        # A previous-version source must not satisfy version 2 submission.
        missing_v2_source = client.post(
            f"/api/news/{article_id}/submit", headers=author_headers
        )
        assert missing_v2_source.status_code == 409
        source_v2 = attach_source(
            client, article_id, author_headers, "revision-v2-source"
        )
        assert source_v2.status_code == 201
        submitted_v2 = client.post(
            f"/api/news/{article_id}/submit", headers=author_headers
        )
        assert submitted_v2.status_code == 200
        fact_check_v2 = add_fact_check(
            client, article_id, fact_checker_headers, suffix="revision-v2-fact-check"
        )
        assert fact_check_v2.status_code == 201
        assert fact_check_v2.json()["version_number"] == 2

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
        author_headers, reviewer_headers, publisher_headers, fact_checker_headers, legal_reviewer_headers = create_workflow_users(client, session_factory)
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
        assert data["sources"][0]["version_number"] == 1
        assert data["approvals"] == []
        assert data["fact_checks"] == []
        assert data["legal_reviews"] == []
    finally:
        app.dependency_overrides.clear()
        Base.metadata.drop_all(bind=engine)
        engine.dispose()



def test_sensitive_story_requires_independent_fact_check_and_legal_clearance():
    client, engine, session_factory = setup_client()
    try:
        (
            author_headers,
            reviewer_headers,
            publisher_headers,
            fact_checker_headers,
            legal_reviewer_headers,
        ) = create_workflow_users(client, session_factory)
        created = client.post(
            "/api/news/drafts",
            headers=author_headers,
            json=draft_payload("sensitive-story-review-test"),
        )
        assert created.status_code == 201
        article_id = created.json()["id"]

        author_risk_change = client.patch(
            f"/api/news/{article_id}/risk",
            headers=author_headers,
            json={
                "risk_level": "routine",
                "rationale": "An author must not classify publication risk.",
            },
        )
        assert author_risk_change.status_code == 403

        risk = client.patch(
            f"/api/news/{article_id}/risk",
            headers=publisher_headers,
            json={
                "risk_level": "sensitive",
                "rationale": "The fictional report includes private-source allegations requiring legal scrutiny.",
            },
        )
        assert risk.status_code == 200
        assert risk.json()["risk_level"] == "sensitive"

        source = attach_source(client, article_id, author_headers, "sensitive-story-evidence")
        assert source.status_code == 201
        submitted = client.post(f"/api/news/{article_id}/submit", headers=author_headers)
        assert submitted.status_code == 200

        # A recorded URL alone is not a fact-check and cannot unlock approval.
        missing_fact_check = client.post(
            f"/api/news/{article_id}/decision",
            headers=reviewer_headers,
            json={"decision": "approved", "note": "This must be blocked."},
        )
        assert missing_fact_check.status_code == 409

        fact_check = add_fact_check(
            client, article_id, fact_checker_headers, suffix="sensitive-fact-check"
        )
        assert fact_check.status_code == 201

        # A sensitive story cannot pass editorial approval without a separate legal reviewer.
        missing_legal = client.post(
            f"/api/news/{article_id}/decision",
            headers=reviewer_headers,
            json={"decision": "approved", "note": "Legal clearance is still missing."},
        )
        assert missing_legal.status_code == 409

        same_identity_legal = add_legal_review(
            client, article_id, fact_checker_headers
        )
        assert same_identity_legal.status_code == 403

        legal = add_legal_review(client, article_id, legal_reviewer_headers)
        assert legal.status_code == 201
        assert legal.json()["decision"] == "cleared"
        assert legal.json()["version_number"] == 1

        # A later hold supersedes the earlier clearance for this exact version.
        hold = add_legal_review(
            client,
            article_id,
            legal_reviewer_headers,
            decision="hold",
            areas=["privacy"],
        )
        assert hold.status_code == 201
        blocked_by_hold = client.post(
            f"/api/news/{article_id}/decision",
            headers=reviewer_headers,
            json={"decision": "approved", "note": "The latest legal decision is a hold."},
        )
        assert blocked_by_hold.status_code == 409

        cleared_again = add_legal_review(client, article_id, legal_reviewer_headers)
        assert cleared_again.status_code == 201
        approved = client.post(
            f"/api/news/{article_id}/decision",
            headers=reviewer_headers,
            json={"decision": "approved", "note": "Both independent review gates passed."},
        )
        assert approved.status_code == 200

        # The publisher cannot double as the editorial approver.
        own_approval_publish = client.post(
            f"/api/news/{article_id}/publish",
            headers=reviewer_headers,
        )
        assert own_approval_publish.status_code == 403

        published = client.post(
            f"/api/news/{article_id}/publish",
            headers=publisher_headers,
        )
        assert published.status_code == 200
        assert published.json()["status"] == "published"

        detail = client.get(
            f"/api/news/{article_id}/editorial-detail",
            headers=reviewer_headers,
        )
        assert detail.status_code == 200
        assert len(detail.json()["fact_checks"]) == 1
        assert [item["decision"] for item in detail.json()["legal_reviews"]] == [
            "cleared", "hold", "cleared"
        ]
    finally:
        app.dependency_overrides.clear()
        Base.metadata.drop_all(bind=engine)
        engine.dispose()


def test_fact_check_for_an_old_version_cannot_unlock_a_new_version():
    client, engine, session_factory = setup_client()
    try:
        (
            author_headers,
            reviewer_headers,
            publisher_headers,
            fact_checker_headers,
            legal_reviewer_headers,
        ) = create_workflow_users(client, session_factory)
        created = client.post(
            "/api/news/drafts",
            headers=author_headers,
            json=draft_payload("old-fact-check-version-test"),
        )
        article_id = created.json()["id"]
        attach_source(client, article_id, author_headers, "old-version-source")
        client.post(f"/api/news/{article_id}/submit", headers=author_headers)

        old_check = add_fact_check(
            client, article_id, fact_checker_headers, suffix="version-one-facts"
        )
        assert old_check.status_code == 201
        revision = client.post(
            f"/api/news/{article_id}/decision",
            headers=reviewer_headers,
            json={"decision": "revision_required", "note": "Create a new version."},
        )
        assert revision.status_code == 200

        revised = client.patch(
            f"/api/news/{article_id}",
            headers=author_headers,
            json={"body": "A materially revised fictional test report with more context.", "edit_note": "Version 2"},
        )
        assert revised.status_code == 200
        assert revised.json()["current_version_number"] == 2
        attach_source(client, article_id, author_headers, "new-version-source")
        client.post(f"/api/news/{article_id}/submit", headers=author_headers)

        stale_approval = client.post(
            f"/api/news/{article_id}/decision",
            headers=reviewer_headers,
            json={"decision": "approved", "note": "Old evidence must not apply."},
        )
        assert stale_approval.status_code == 409

        new_check = add_fact_check(
            client, article_id, fact_checker_headers, suffix="version-two-facts"
        )
        assert new_check.status_code == 201
        approved = client.post(
            f"/api/news/{article_id}/decision",
            headers=reviewer_headers,
            json={"decision": "approved", "note": "Version 2 has its own fact-check."},
        )
        assert approved.status_code == 200
        published = client.post(
            f"/api/news/{article_id}/publish",
            headers=publisher_headers,
        )
        assert published.status_code == 200
        assert published.json()["published_version_number"] == 2
    finally:
        app.dependency_overrides.clear()
        Base.metadata.drop_all(bind=engine)
        engine.dispose()



def test_publisher_cannot_also_fact_check_the_same_story():
    client, engine, session_factory = setup_client()
    try:
        (
            author_headers,
            reviewer_headers,
            publisher_headers,
            fact_checker_headers,
            legal_reviewer_headers,
        ) = create_workflow_users(client, session_factory)
        created = client.post(
            "/api/news/drafts",
            headers=author_headers,
            json=draft_payload("publisher-fact-check-separation-test"),
        )
        article_id = created.json()["id"]
        attach_source(client, article_id, author_headers, "publisher-fact-check-source")
        client.post(f"/api/news/{article_id}/submit", headers=author_headers)

        # The editor-in-chief role is allowed to fact-check, but cannot then publish the same item.
        fact_check = add_fact_check(
            client, article_id, publisher_headers, suffix="publisher-as-fact-checker"
        )
        assert fact_check.status_code == 201
        approved = client.post(
            f"/api/news/{article_id}/decision",
            headers=reviewer_headers,
            json={"decision": "approved", "note": "Approval by a separate editor."},
        )
        assert approved.status_code == 200

        blocked_publisher = client.post(
            f"/api/news/{article_id}/publish",
            headers=publisher_headers,
        )
        assert blocked_publisher.status_code == 403

        admin_headers = create_role_user(
            client,
            session_factory,
            "independent-admin@example.com",
            "a-very-long-independent-admin-password",
            "super_admin",
        )
        published = client.post(
            f"/api/news/{article_id}/publish",
            headers=admin_headers,
        )
        assert published.status_code == 200
    finally:
        app.dependency_overrides.clear()
        Base.metadata.drop_all(bind=engine)
        engine.dispose()
