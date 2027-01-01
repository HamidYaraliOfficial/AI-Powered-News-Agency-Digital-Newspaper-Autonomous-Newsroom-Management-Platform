from datetime import datetime, timezone

from fastapi.testclient import TestClient
from sqlalchemy import create_engine, func, select
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app.database import get_db
from app.main import app
from app.models import (
    UserNotification,
    Base,
    NewsArticle,
    NewsComment,
    NewsCommentAppeal,
    NewsCommentEvent,
    NewsCommentReport,
    NewsCommentUserBlock,
    NewsVersion,
    Permission,
    Role,
    RolePermission,
    User,
    UserRole,
)


COMMENT_PERMISSIONS = {
    "comments.create": ("comments", "create"),
    "comments.report": ("comments", "report"),
    "comments.appeal": ("comments", "appeal"),
    "comments.moderate": ("comments", "moderate"),
}


def build_client():
    engine = create_engine(
        "sqlite://",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    SessionLocal = sessionmaker(bind=engine, autoflush=False, autocommit=False)
    Base.metadata.create_all(bind=engine)

    grants = {
        "reader": ["comments.create", "comments.report", "comments.appeal"],
        "section_editor": [
            "comments.create", "comments.report", "comments.appeal", "comments.moderate"
        ],
    }
    with SessionLocal() as db:
        roles = {}
        for slug in grants:
            role = Role(
                slug=slug,
                display_name=slug.replace("_", " ").title(),
                description="Comment API test role",
                is_system=True,
                is_active=True,
            )
            db.add(role)
            roles[slug] = role
        permissions = {}
        for slug, (resource, action) in COMMENT_PERMISSIONS.items():
            permission = Permission(
                slug=slug,
                resource=resource,
                action=action,
                description="Comment API test permission",
            )
            db.add(permission)
            permissions[slug] = permission
        db.flush()
        for role_slug, permission_slugs in grants.items():
            for permission_slug in permission_slugs:
                db.add(
                    RolePermission(
                        role_id=roles[role_slug].id,
                        permission_id=permissions[permission_slug].id,
                    )
                )
        db.commit()

    def override_get_db():
        db = SessionLocal()
        try:
            yield db
        finally:
            db.close()

    app.dependency_overrides[get_db] = override_get_db
    return TestClient(app), engine, SessionLocal


def register_login(client, email: str) -> tuple[str, str]:
    password = "a-very-long-comments-test-password"
    registered = client.post(
        "/api/auth/register",
        json={"email": email, "password": password},
    )
    assert registered.status_code == 201, registered.text
    login = client.post(
        "/api/auth/login",
        json={"email": email, "password": password},
    )
    assert login.status_code == 200, login.text
    return login.json()["access_token"], login.json()["user"]["id"]


def headers(token: str) -> dict[str, str]:
    return {"Authorization": f"Bearer {token}"}


def grant_role(SessionLocal, user_id: str, role_slug: str) -> None:
    with SessionLocal() as db:
        role = db.scalar(select(Role).where(Role.slug == role_slug))
        assert role is not None
        db.add(UserRole(user_id=user_id, role_id=role.id))
        db.commit()


def seed_published_article(SessionLocal, author_user_id: str, slug: str) -> str:
    now = datetime.now(timezone.utc)
    with SessionLocal() as db:
        article = NewsArticle(
            slug=slug,
            title="Published comments test article",
            subtitle=None,
            summary="A public summary for the comment integration test.",
            body="A public article body with enough text for a comment integration test.",
            author_user_id=author_user_id,
            status="published",
            current_version_number=1,
            published_version_number=1,
            published_at=now,
        )
        db.add(article)
        db.flush()
        db.add(
            NewsVersion(
                article_id=article.id,
                version_number=1,
                title=article.title,
                subtitle=None,
                summary=article.summary,
                body=article.body,
                content_type="news",
                edit_note="Test article",
                created_by_user_id=author_user_id,
                created_at=now,
            )
        )
        db.commit()
        return article.id


def test_comments_are_pending_until_moderated_and_edits_return_to_review():
    client, engine, SessionLocal = build_client()
    try:
        reader_token, reader_id = register_login(client, "comment-author@example.com")
        editor_token, editor_id = register_login(client, "comment-editor@example.com")
        grant_role(SessionLocal, editor_id, "section_editor")
        article_id = seed_published_article(SessionLocal, reader_id, "comment-test-story")

        created = client.post(
            "/api/news/comment-test-story/comments",
            headers=headers(reader_token),
            json={"content": "This is a useful reader comment."},
        )
        assert created.status_code == 201, created.text
        comment_id = created.json()["id"]
        assert created.json()["status"] == "pending"

        public_before = client.get("/api/news/comment-test-story/comments")
        assert public_before.status_code == 200
        assert public_before.json()["items"] == []

        approved = client.patch(
            f"/api/comments/manage/{comment_id}",
            headers=headers(editor_token),
            json={"status": "approved"},
        )
        assert approved.status_code == 200, approved.text
        public_after = client.get("/api/news/comment-test-story/comments")
        assert len(public_after.json()["items"]) == 1
        assert "author_email" not in public_after.json()["items"][0]

        edited = client.patch(
            f"/api/comments/{comment_id}",
            headers=headers(reader_token),
            json={"content": "An edited public comment now needs another review."},
        )
        assert edited.status_code == 200, edited.text
        assert edited.json()["status"] == "pending"
        assert client.get("/api/news/comment-test-story/comments").json()["items"] == []

        with SessionLocal() as db:
            comment = db.get(NewsComment, comment_id)
            assert comment is not None
            assert comment.edited_at is not None
            events = db.scalar(
                select(func.count(NewsCommentEvent.id)).where(
                    NewsCommentEvent.comment_id == comment_id
                )
            )
            assert events == 3
    finally:
        app.dependency_overrides.clear()
        Base.metadata.drop_all(bind=engine)
        engine.dispose()


def test_unique_reports_hide_comment_and_accepted_appeal_returns_it_to_review():
    client, engine, SessionLocal = build_client()
    try:
        author_token, author_id = register_login(client, "reported-comment-author@example.com")
        editor_token, editor_id = register_login(client, "comment-moderator@example.com")
        grant_role(SessionLocal, editor_id, "section_editor")
        seed_published_article(SessionLocal, author_id, "reported-comment-story")

        created = client.post(
            "/api/news/reported-comment-story/comments",
            headers=headers(author_token),
            json={"content": "A comment that will be reported by three different readers."},
        )
        assert created.status_code == 201, created.text
        comment_id = created.json()["id"]
        approved = client.patch(
            f"/api/comments/manage/{comment_id}",
            headers=headers(editor_token),
            json={"status": "approved"},
        )
        assert approved.status_code == 200

        reporter_tokens = []
        for index in range(3):
            token, _ = register_login(client, f"comment-reporter-{index}@example.com")
            reporter_tokens.append(token)

        for index, token in enumerate(reporter_tokens):
            reported = client.post(
                f"/api/comments/{comment_id}/reports",
                headers=headers(token),
                json={"reason": "spam", "details": f"Duplicate or irrelevant content report {index}."},
            )
            assert reported.status_code == 201, reported.text
            if index < 2:
                assert reported.json()["status"] == "approved"
            else:
                assert reported.json()["status"] == "reported"

        duplicate = client.post(
            f"/api/comments/{comment_id}/reports",
            headers=headers(reporter_tokens[0]),
            json={"reason": "abuse", "details": "A duplicate report must not increase the count."},
        )
        assert duplicate.status_code == 409

        public_hidden = client.get("/api/news/reported-comment-story/comments")
        assert public_hidden.status_code == 200
        assert public_hidden.json()["items"] == []

        appeal = client.post(
            f"/api/comments/{comment_id}/appeals",
            headers=headers(author_token),
            json={"reason": "I believe the report threshold was triggered incorrectly and request a review."},
        )
        assert appeal.status_code == 201, appeal.text
        appeal_id = appeal.json()["id"]

        accepted = client.patch(
            f"/api/comments/manage/appeals/{appeal_id}",
            headers=headers(editor_token),
            json={
                "status": "accepted",
                "reviewer_note": "Appeal accepted. The comment is returned to the moderation queue.",
            },
        )
        assert accepted.status_code == 200, accepted.text
        assert accepted.json()["status"] == "accepted"
        appeal_notifications = client.get("/api/notifications", headers=headers(author_token))
        assert appeal_notifications.status_code == 200
        assert len(appeal_notifications.json()["items"]) == 3
        assert all(
            item["notification_type"] == "comment_moderation_update"
            for item in appeal_notifications.json()["items"]
        )
        assert any("تأیید" in item["title"] for item in appeal_notifications.json()["items"])
        assert any("پنهان" in item["title"] for item in appeal_notifications.json()["items"])
        assert any("اعتراض" in item["title"] for item in appeal_notifications.json()["items"])

        with SessionLocal() as db:
            comment = db.get(NewsComment, comment_id)
            assert comment is not None
            assert comment.status == "pending"
            assert comment.report_count == 3
            reports = db.scalars(
                select(NewsCommentReport).where(
                    NewsCommentReport.comment_id == comment_id
                )
            ).all()
            assert len(reports) == 3
            assert all(report.status == "open" for report in reports)
    finally:
        app.dependency_overrides.clear()
        Base.metadata.drop_all(bind=engine)
        engine.dispose()


def test_comment_moderation_is_permission_gated_and_private_comments_are_not_exposed():
    client, engine, SessionLocal = build_client()
    try:
        author_token, author_id = register_login(client, "private-comment-author@example.com")
        ordinary_reader_token, _ = register_login(client, "ordinary-comment-reader@example.com")
        seed_published_article(SessionLocal, author_id, "private-comment-story")
        created = client.post(
            "/api/news/private-comment-story/comments",
            headers=headers(author_token),
            json={"content": "This comment remains private until approved."},
        )
        assert created.status_code == 201
        comment_id = created.json()["id"]

        denied = client.get(
            "/api/comments/manage",
            headers=headers(ordinary_reader_token),
        )
        assert denied.status_code == 403

        cannot_read_pending = client.get("/api/news/private-comment-story/comments")
        assert cannot_read_pending.status_code == 200
        assert cannot_read_pending.json()["items"] == []

        cannot_edit_other = client.patch(
            f"/api/comments/{comment_id}",
            headers=headers(ordinary_reader_token),
            json={"content": "Trying to alter somebody else's comment."},
        )
        assert cannot_edit_other.status_code == 404
    finally:
        app.dependency_overrides.clear()
        Base.metadata.drop_all(bind=engine)
        engine.dispose()


def test_moderator_can_open_a_reported_comment_outside_the_selected_queue():
    client, engine, SessionLocal = build_client()
    try:
        author_token, author_id = register_login(client, "moderated-detail-author@example.com")
        editor_token, editor_id = register_login(client, "moderated-detail-editor@example.com")
        reader_token, _ = register_login(client, "moderated-detail-reader@example.com")
        grant_role(SessionLocal, editor_id, "section_editor")
        seed_published_article(SessionLocal, author_id, "moderated-detail-story")

        created = client.post(
            "/api/news/moderated-detail-story/comments",
            headers=headers(author_token),
            json={"content": "This pending comment can be opened by its moderator."},
        )
        assert created.status_code == 201, created.text
        comment_id = created.json()["id"]

        detail = client.get(
            f"/api/comments/manage/{comment_id}",
            headers=headers(editor_token),
        )
        assert detail.status_code == 200, detail.text
        assert detail.json()["id"] == comment_id
        assert detail.json()["status"] == "pending"
        assert detail.json()["author_email"] == "moderated-detail-author@example.com"

        denied = client.get(
            f"/api/comments/manage/{comment_id}",
            headers=headers(reader_token),
        )
        assert denied.status_code == 403
    finally:
        app.dependency_overrides.clear()
        Base.metadata.drop_all(bind=engine)
        engine.dispose()


def test_moderator_can_suspend_only_comment_posting_and_lift_the_block():
    client, engine, SessionLocal = build_client()
    try:
        reader_token, reader_id = register_login(client, "comment-suspension-reader@example.com")
        moderator_token, moderator_id = register_login(client, "comment-suspension-moderator@example.com")
        grant_role(SessionLocal, moderator_id, "section_editor")
        seed_published_article(SessionLocal, reader_id, "comment-suspension-story")

        created_block = client.post(
            f"/api/comments/manage/users/{reader_id}/blocks",
            headers=headers(moderator_token),
            json={
                "reason": "Repeated abusive comments after prior moderation warnings.",
                "expires_at": "2030-01-01T12:00:00+00:00",
            },
        )
        assert created_block.status_code == 201, created_block.text
        block_id = created_block.json()["id"]
        assert created_block.json()["user_id"] == reader_id
        assert created_block.json()["lifted_at"] is None
        suspension_notice = client.get("/api/notifications", headers=headers(reader_token))
        assert suspension_notice.status_code == 200
        assert len(suspension_notice.json()["items"]) == 1
        assert "محدودیت" in suspension_notice.json()["items"][0]["title"]

        blocked_comment = client.post(
            "/api/news/comment-suspension-story/comments",
            headers=headers(reader_token),
            json={"content": "This post must be refused while the comment-only block is active."},
        )
        assert blocked_comment.status_code == 403
        assert "Repeated abusive comments" in blocked_comment.json()["detail"]

        listed = client.get(
            f"/api/comments/manage/users/{reader_id}/blocks",
            headers=headers(moderator_token),
        )
        assert listed.status_code == 200
        assert [item["id"] for item in listed.json()["items"]] == [block_id]

        lifted = client.post(
            f"/api/comments/manage/blocks/{block_id}/lift",
            headers=headers(moderator_token),
            json={"reason": "The appeal was accepted and the temporary comment restriction is lifted."},
        )
        assert lifted.status_code == 200, lifted.text
        assert lifted.json()["lifted_at"] is not None
        restored_notices = client.get("/api/notifications", headers=headers(reader_token))
        assert restored_notices.status_code == 200
        assert len(restored_notices.json()["items"]) == 2
        assert any("رفع شد" in item["title"] for item in restored_notices.json()["items"])

        allowed_comment = client.post(
            "/api/news/comment-suspension-story/comments",
            headers=headers(reader_token),
            json={"content": "Comment access works again after the suspension was lifted."},
        )
        assert allowed_comment.status_code == 201, allowed_comment.text

        with SessionLocal() as db:
            block = db.get(NewsCommentUserBlock, block_id)
            assert block is not None
            assert block.lifted_by_user_id == moderator_id
            assert block.lift_reason is not None
    finally:
        app.dependency_overrides.clear()
        Base.metadata.drop_all(bind=engine)
        engine.dispose()


def test_moderation_decisions_notify_only_the_comment_author_and_disallow_self_review():
    client, engine, SessionLocal = build_client()
    try:
        author_token, author_id = register_login(client, "comment-notification-author@example.com")
        moderator_token, moderator_id = register_login(client, "comment-notification-moderator@example.com")
        other_token, other_id = register_login(client, "comment-notification-other@example.com")
        grant_role(SessionLocal, moderator_id, "section_editor")
        seed_published_article(SessionLocal, author_id, "comment-notification-story")

        created = client.post(
            "/api/news/comment-notification-story/comments",
            headers=headers(author_token),
            json={"content": "Please review this comment and notify me about the result."},
        )
        assert created.status_code == 201, created.text
        comment_id = created.json()["id"]

        approved = client.patch(
            f"/api/comments/manage/{comment_id}",
            headers=headers(moderator_token),
            json={"status": "approved"},
        )
        assert approved.status_code == 200, approved.text

        author_inbox = client.get("/api/notifications", headers=headers(author_token))
        assert author_inbox.status_code == 200, author_inbox.text
        assert len(author_inbox.json()["items"]) == 1
        notification = author_inbox.json()["items"][0]
        assert notification["notification_type"] == "comment_moderation_update"
        assert notification["resource_type"] == "news_comment"
        assert notification["resource_id"] == comment_id
        assert notification["action_url"] == "/account/comments"
        assert "تأیید" in notification["title"]

        other_inbox = client.get("/api/notifications", headers=headers(other_token))
        assert other_inbox.status_code == 200
        assert other_inbox.json()["items"] == []

        # A moderator who authored a comment must not decide on their own content.
        own_comment = client.post(
            "/api/news/comment-notification-story/comments",
            headers=headers(moderator_token),
            json={"content": "This comment belongs to the moderator and needs independent review."},
        )
        assert own_comment.status_code == 201, own_comment.text
        own_decision = client.patch(
            f"/api/comments/manage/{own_comment.json()['id']}",
            headers=headers(moderator_token),
            json={"status": "approved"},
        )
        assert own_decision.status_code == 403

        with SessionLocal() as db:
            moderator_notifications = db.scalars(
                select(UserNotification).where(
                    UserNotification.recipient_user_id == moderator_id
                )
            ).all()
            assert moderator_notifications == []
    finally:
        app.dependency_overrides.clear()
        Base.metadata.drop_all(bind=engine)
        engine.dispose()


def test_appeal_requires_a_moderator_other_than_the_original_decision_maker():
    client, engine, SessionLocal = build_client()
    try:
        author_token, author_id = register_login(client, "appeal-separation-author@example.com")
        original_token, original_id = register_login(client, "appeal-original-moderator@example.com")
        independent_token, independent_id = register_login(client, "appeal-independent-moderator@example.com")
        grant_role(SessionLocal, original_id, "section_editor")
        grant_role(SessionLocal, independent_id, "section_editor")
        seed_published_article(SessionLocal, author_id, "appeal-separation-story")

        created = client.post(
            "/api/news/appeal-separation-story/comments",
            headers=headers(author_token),
            json={"content": "This comment is rejected and then appealed for independent review."},
        )
        assert created.status_code == 201, created.text
        comment_id = created.json()["id"]

        rejected = client.patch(
            f"/api/comments/manage/{comment_id}",
            headers=headers(original_token),
            json={
                "status": "rejected",
                "reason": "The original moderator determined this comment violates the discussion rules.",
            },
        )
        assert rejected.status_code == 200, rejected.text

        appeal = client.post(
            f"/api/comments/{comment_id}/appeals",
            headers=headers(author_token),
            json={"reason": "I disagree with the rejection and request a different moderator to review the context."},
        )
        assert appeal.status_code == 201, appeal.text
        appeal_id = appeal.json()["id"]

        same_moderator = client.patch(
            f"/api/comments/manage/appeals/{appeal_id}",
            headers=headers(original_token),
            json={
                "status": "accepted",
                "reviewer_note": "The original reviewer must not decide this appeal.",
            },
        )
        assert same_moderator.status_code == 403

        independent_review = client.patch(
            f"/api/comments/manage/appeals/{appeal_id}",
            headers=headers(independent_token),
            json={
                "status": "accepted",
                "reviewer_note": "Independent review accepts the appeal and returns the comment to the pending queue.",
            },
        )
        assert independent_review.status_code == 200, independent_review.text
        assert independent_review.json()["status"] == "accepted"

        with SessionLocal() as db:
            comment = db.get(NewsComment, comment_id)
            assert comment is not None
            assert comment.status == "pending"
            appeal_record = db.get(NewsCommentAppeal, appeal_id)
            assert appeal_record is not None
            assert appeal_record.reviewer_user_id == independent_id
    finally:
        app.dependency_overrides.clear()
        Base.metadata.drop_all(bind=engine)
        engine.dispose()
