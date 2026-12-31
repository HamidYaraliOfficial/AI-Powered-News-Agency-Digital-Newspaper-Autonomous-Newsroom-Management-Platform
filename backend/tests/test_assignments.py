from datetime import datetime, timedelta, timezone

from fastapi.testclient import TestClient
from sqlalchemy import create_engine, select
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app.database import get_db
from app.main import app
from app.models import (
    Base,
    NewsArticle,
    NewsAssignmentEvent,
    Permission,
    Role,
    RolePermission,
    User,
    UserRole,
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
    client = TestClient(app)
    with factory() as db:
        role_rows = [
            Role(slug=slug, display_name=slug, description=slug, is_system=True, is_active=True)
            for slug in ("reader", "reporter", "section_editor", "fact_checker", "legal_reviewer", "editor_in_chief")
        ]
        permission_rows = [
            Permission(slug=slug, resource="news", action=slug.split(".")[1], description=slug)
            for slug in (
                "news.assign", "news.create", "news.review", "news.fact_check",
                "news.legal_review", "news.publish",
            )
        ]
        db.add_all(role_rows + permission_rows)
        db.flush()
        roles = {role.slug: role.id for role in role_rows}
        permissions = {permission.slug: permission.id for permission in permission_rows}
        mapping = {
            "reporter": ["news.create"],
            "section_editor": ["news.assign", "news.review"],
            "fact_checker": ["news.fact_check"],
            "legal_reviewer": ["news.legal_review"],
            "editor_in_chief": ["news.assign", "news.review", "news.publish"],
        }
        for role_slug, permission_slugs in mapping.items():
            for permission_slug in permission_slugs:
                db.add(RolePermission(
                    role_id=roles[role_slug],
                    permission_id=permissions[permission_slug],
                ))
        db.commit()
    return client, engine, factory, roles


def create_user(client, factory, roles, email, role_slug):
    password = "a-very-long-assignment-test-password"
    response = client.post(
        "/api/auth/register",
        json={"email": email, "password": password},
    )
    assert response.status_code == 201, response.text
    with factory() as db:
        user = db.scalar(select(User).where(User.email == email))
        assert user is not None
        user.role = role_slug
        db.query(UserRole).filter(UserRole.user_id == user.id).delete(synchronize_session=False)
        db.add(UserRole(user_id=user.id, role_id=roles[role_slug]))
        db.commit()
        user_id = user.id
    login = client.post(
        "/api/auth/login",
        json={"email": email, "password": password},
    )
    assert login.status_code == 200, login.text
    return {"Authorization": "Bearer " + login.json()["access_token"]}, user_id


def create_article(factory, author_id, slug="assignment-test-story"):
    with factory() as db:
        article = NewsArticle(
            slug=slug,
            title="Assignment Test Story",
            summary="A synthetic article used to test newsroom task assignments.",
            body="This content is only test data for the assignment API and event history.",
            author_user_id=author_id,
            status="draft",
            current_version_number=1,
        )
        db.add(article)
        db.commit()
        db.refresh(article)
        return article.id


def test_manager_assigns_qualified_staff_and_assignee_completes_with_event_history():
    client, engine, factory, roles = setup_client()
    try:
        manager, _ = create_user(client, factory, roles, "manager-assignment@example.com", "section_editor")
        assignee, assignee_id = create_user(client, factory, roles, "reporter-assignment@example.com", "reporter")
        outsider, _ = create_user(client, factory, roles, "reader-assignment@example.com", "reader")
        article_id = create_article(factory, assignee_id, "assignment-progress-story")

        candidates = client.get(
            "/api/assignments/staff?assignment_type=reporting&query=reporter-assignment",
            headers=manager,
        )
        assert candidates.status_code == 200, candidates.text
        assert [row["id"] for row in candidates.json()] == [assignee_id]

        due_at = (datetime.now(timezone.utc) + timedelta(days=2)).isoformat()
        created = client.post(
            f"/api/news/{article_id}/assignments",
            headers=manager,
            json={
                "assigned_to_user_id": assignee_id,
                "assignment_type": "reporting",
                "priority": "high",
                "due_at": due_at,
                "note": "Prepare the first sourced draft.",
            },
        )
        assert created.status_code == 201, created.text
        assignment_id = created.json()["id"]
        assert created.json()["status"] == "assigned"
        assert created.json()["priority"] == "high"

        assignee_inbox = client.get("/api/notifications?unread_only=true", headers=assignee)
        assert assignee_inbox.status_code == 200
        assert assignee_inbox.json()["unread_count"] == 1
        assert assignee_inbox.json()["items"][0]["notification_type"] == "assignment_created"
        assert assignee_inbox.json()["items"][0]["resource_id"] == assignment_id
        assert client.get("/api/notifications", headers=manager).json()["unread_count"] == 0

        duplicate = client.post(
            f"/api/news/{article_id}/assignments",
            headers=manager,
            json={
                "assigned_to_user_id": assignee_id,
                "assignment_type": "reporting",
            },
        )
        assert duplicate.status_code == 409

        denied = client.patch(
            f"/api/assignments/{assignment_id}",
            headers=outsider,
            json={"status": "accepted"},
        )
        assert denied.status_code == 403

        for next_status in ("accepted", "in_progress", "completed"):
            changed = client.patch(
                f"/api/assignments/{assignment_id}",
                headers=assignee,
                json={"status": next_status, "note": "Progress updated."},
            )
            assert changed.status_code == 200, changed.text
            assert changed.json()["status"] == next_status

        mine = client.get("/api/assignments/mine?status=completed", headers=assignee)
        assert mine.status_code == 200
        assert [row["id"] for row in mine.json()] == [assignment_id]

        manager_inbox = client.get("/api/notifications?unread_only=true", headers=manager)
        assert manager_inbox.status_code == 200
        assert manager_inbox.json()["unread_count"] == 3
        assert all(
            item["notification_type"] == "assignment_status_changed"
            and item["resource_id"] == assignment_id
            for item in manager_inbox.json()["items"]
        )

        events = client.get(f"/api/assignments/{assignment_id}/events", headers=assignee)
        assert events.status_code == 200
        assert [event["event_type"] for event in events.json()] == [
            "created", "status_changed", "status_changed", "status_changed"
        ]
        assert [event["to_status"] for event in events.json()] == [
            "assigned", "accepted", "in_progress", "completed"
        ]
        with factory() as db:
            persisted_events = db.scalars(
                select(NewsAssignmentEvent).where(NewsAssignmentEvent.assignment_id == assignment_id)
            ).all()
            assert len(persisted_events) == 4
    finally:
        app.dependency_overrides.clear()
        Base.metadata.drop_all(bind=engine)
        engine.dispose()


def test_assignment_requires_manager_permission_and_qualified_assignee():
    client, engine, factory, roles = setup_client()
    try:
        manager, _ = create_user(client, factory, roles, "assignment-manager-2@example.com", "section_editor")
        reporter, reporter_id = create_user(client, factory, roles, "assignment-reporter-2@example.com", "reporter")
        reader, reader_id = create_user(client, factory, roles, "assignment-reader-2@example.com", "reader")
        article_id = create_article(factory, reporter_id, "assignment-guard-story")

        no_permission = client.post(
            f"/api/news/{article_id}/assignments",
            headers=reporter,
            json={"assigned_to_user_id": reader_id, "assignment_type": "reporting"},
        )
        assert no_permission.status_code == 403

        unqualified = client.post(
            f"/api/news/{article_id}/assignments",
            headers=manager,
            json={"assigned_to_user_id": reader_id, "assignment_type": "reporting"},
        )
        assert unqualified.status_code == 422

        naive_due = client.post(
            f"/api/news/{article_id}/assignments",
            headers=manager,
            json={
                "assigned_to_user_id": reporter_id,
                "assignment_type": "reporting",
                "due_at": "2031-01-01T10:00:00",
            },
        )
        assert naive_due.status_code == 422

        past_due = client.post(
            f"/api/news/{article_id}/assignments",
            headers=manager,
            json={
                "assigned_to_user_id": reporter_id,
                "assignment_type": "reporting",
                "due_at": "2020-01-01T10:00:00Z",
            },
        )
        assert past_due.status_code == 422
    finally:
        app.dependency_overrides.clear()
        Base.metadata.drop_all(bind=engine)
        engine.dispose()


def test_fact_check_and_legal_assignments_cannot_be_given_to_story_author():
    client, engine, factory, roles = setup_client()
    try:
        manager, _ = create_user(client, factory, roles, "assignment-manager-3@example.com", "section_editor")
        author, author_id = create_user(client, factory, roles, "assignment-author-3@example.com", "fact_checker")
        with factory() as db:
            db.add(UserRole(user_id=author_id, role_id=roles["legal_reviewer"]))
            db.commit()
        article_id = create_article(factory, author_id, "independent-review-assignment")

        fact = client.post(
            f"/api/news/{article_id}/assignments",
            headers=manager,
            json={"assigned_to_user_id": author_id, "assignment_type": "fact_check"},
        )
        legal = client.post(
            f"/api/news/{article_id}/assignments",
            headers=manager,
            json={"assigned_to_user_id": author_id, "assignment_type": "legal_review"},
        )
        assert fact.status_code == 409
        assert legal.status_code == 409
    finally:
        app.dependency_overrides.clear()
        Base.metadata.drop_all(bind=engine)
        engine.dispose()


def test_assignment_manager_can_cancel_but_assignee_cannot_cancel_or_reopen_terminal_task():
    client, engine, factory, roles = setup_client()
    try:
        manager, _ = create_user(client, factory, roles, "assignment-manager-4@example.com", "section_editor")
        assignee, assignee_id = create_user(client, factory, roles, "assignment-reporter-4@example.com", "reporter")
        article_id = create_article(factory, assignee_id, "assignment-cancel-story")

        created = client.post(
            f"/api/news/{article_id}/assignments",
            headers=manager,
            json={"assigned_to_user_id": assignee_id, "assignment_type": "reporting"},
        )
        assert created.status_code == 201, created.text
        assignment_id = created.json()["id"]

        assignee_cancel = client.patch(
            f"/api/assignments/{assignment_id}",
            headers=assignee,
            json={"status": "cancelled"},
        )
        assert assignee_cancel.status_code == 403

        manager_cancel = client.patch(
            f"/api/assignments/{assignment_id}",
            headers=manager,
            json={"status": "cancelled", "note": "Assignment withdrawn by section editor."},
        )
        assert manager_cancel.status_code == 200
        assert manager_cancel.json()["status"] == "cancelled"
        assignee_inbox = client.get("/api/notifications?unread_only=true", headers=assignee)
        assert assignee_inbox.status_code == 200
        assert any(
            item["notification_type"] == "assignment_cancelled"
            and item["resource_id"] == assignment_id
            for item in assignee_inbox.json()["items"]
        )

        reopen = client.patch(
            f"/api/assignments/{assignment_id}",
            headers=assignee,
            json={"status": "in_progress"},
        )
        assert reopen.status_code == 409
    finally:
        app.dependency_overrides.clear()
        Base.metadata.drop_all(bind=engine)
        engine.dispose()
