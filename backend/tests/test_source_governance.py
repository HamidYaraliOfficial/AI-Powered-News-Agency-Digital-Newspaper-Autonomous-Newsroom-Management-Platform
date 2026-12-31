from fastapi.testclient import TestClient
from sqlalchemy import create_engine, select
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app.database import get_db
from app.main import app
from app.models import (
    Base,
    NewsArticle,
    NewsSource,
    NewsSourceReview,
    NewsVersion,
    Permission,
    Role,
    RolePermission,
    User,
    UserRole,
)
from app.security import hash_password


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
            for slug in (
                "reader", "reporter", "section_editor", "editor_in_chief",
                "super_admin", "fact_checker", "legal_reviewer",
            )
        ]
        permission_rows = [
            Permission(slug=slug, resource="news", action=slug.split(".")[-1], description=slug)
            for slug in ("news.create", "news.source.review", "news.source.manage")
        ]
        db.add_all(role_rows + permission_rows)
        db.flush()
        role_ids = {row.slug: row.id for row in role_rows}
        permission_ids = {row.slug: row.id for row in permission_rows}
        mapping = {
            "reporter": ("news.create",),
            "section_editor": ("news.source.manage",),
            "editor_in_chief": ("news.source.manage", "news.source.review"),
            "fact_checker": ("news.source.review",),
            "super_admin": ("news.create", "news.source.manage", "news.source.review"),
        }
        for role_slug, permission_slugs in mapping.items():
            for permission_slug in permission_slugs:
                db.add(RolePermission(
                    role_id=role_ids[role_slug],
                    permission_id=permission_ids[permission_slug],
                ))
        db.commit()

    return client, engine, factory, role_ids


def create_user(client, factory, role_ids, email, role_slug):
    password = "a-very-long-source-governance-password"
    response = client.post(
        "/api/auth/register",
        json={"email": email, "password": password},
    )
    assert response.status_code == 201, response.text

    with factory() as db:
        user = db.scalar(select(User).where(User.email == email))
        assert user is not None
        db.query(UserRole).filter(UserRole.user_id == user.id).delete(synchronize_session=False)
        user.role = role_slug
        db.add(UserRole(user_id=user.id, role_id=role_ids[role_slug]))
        db.commit()
        user_id = user.id

    login = client.post(
        "/api/auth/login",
        json={"email": email, "password": password},
    )
    assert login.status_code == 200, login.text
    return {"Authorization": "Bearer " + login.json()["access_token"]}, user_id


def create_article(factory, author_id, slug):
    with factory() as db:
        article = NewsArticle(
            slug=slug,
            title="Source Governance Test Article",
            summary="Synthetic article used to test source privacy and independent review.",
            body="This content exists only as test data for the source governance API.",
            author_user_id=author_id,
            status="submitted",
            current_version_number=1,
        )
        db.add(article)
        db.flush()
        db.add(NewsVersion(
            article_id=article.id,
            version_number=1,
            title=article.title,
            summary=article.summary,
            body=article.body,
            created_by_user_id=author_id,
        ))
        db.commit()
        return article.id


def add_source(client, author_headers, article_id, confidentiality="confidential", title="Protected Source Identity"):
    response = client.post(
        f"/api/news/{article_id}/sources",
        headers=author_headers,
        json={
            "title": title,
            "url": "https://source.example.org/original-record",
            "source_type": "document",
            "confidentiality_level": confidentiality,
            "note": "The original contact record and provenance details are confidential.",
        },
    )
    assert response.status_code == 201, response.text
    return response.json()["id"]


def test_confidential_source_is_redacted_from_other_section_editors_and_visible_to_creator():
    client, engine, factory, role_ids = setup_client()
    try:
        author_headers, author_id = create_user(
            client, factory, role_ids, "source-author@example.com", "section_editor"
        )
        other_editor_headers, _ = create_user(
            client, factory, role_ids, "source-other-editor@example.com", "section_editor"
        )
        article_id = create_article(factory, author_id, "confidential-source-story")
        source_id = add_source(client, author_headers, article_id)

        owner_detail = client.get(
            f"/api/news/{article_id}/editorial-detail",
            headers=author_headers,
        )
        assert owner_detail.status_code == 200, owner_detail.text
        owner_source = next(item for item in owner_detail.json()["sources"] if item["id"] == source_id)
        assert owner_source["title"] == "Protected Source Identity"
        assert owner_source["url"] == "https://source.example.org/original-record"
        assert owner_source["is_redacted"] is False

        colleague_detail = client.get(
            f"/api/news/{article_id}/editorial-detail",
            headers=other_editor_headers,
        )
        assert colleague_detail.status_code == 200, colleague_detail.text
        colleague_source = next(item for item in colleague_detail.json()["sources"] if item["id"] == source_id)
        assert colleague_source["title"] == "[منبع محرمانه]"
        assert colleague_source["url"] is None
        assert colleague_source["note"] is None
        assert colleague_source["created_by_user_id"] is None
        assert colleague_source["is_redacted"] is True
        assert not any(review["source_id"] == source_id for review in colleague_detail.json()["source_reviews"])
    finally:
        app.dependency_overrides.clear()
        Base.metadata.drop_all(bind=engine)
        engine.dispose()


def test_independent_fact_checker_can_review_source_with_evidence_and_updates_status():
    client, engine, factory, role_ids = setup_client()
    try:
        author_headers, author_id = create_user(
            client, factory, role_ids, "source-author-review@example.com", "section_editor"
        )
        reviewer_headers, reviewer_id = create_user(
            client, factory, role_ids, "source-reviewer@example.com", "fact_checker"
        )
        article_id = create_article(factory, author_id, "source-review-success")
        source_id = add_source(client, author_headers, article_id)

        response = client.post(
            f"/api/news/{article_id}/sources/{source_id}/review",
            headers=reviewer_headers,
            json={
                "decision": "verified",
                "review_method": "primary_document",
                "evidence_note": "The reviewer opened the original document and compared its date, issuer and reference number with the cited statement.",
                "evidence_digest": "a" * 64,
            },
        )
        assert response.status_code == 201, response.text
        assert response.json()["decision"] == "verified"
        assert response.json()["reviewer_user_id"] == reviewer_id

        with factory() as db:
            source = db.get(NewsSource, source_id)
            assert source is not None
            assert source.lifecycle_status == "active"
            reviews = db.scalars(
                select(NewsSourceReview).where(NewsSourceReview.source_id == source_id)
            ).all()
            assert len(reviews) == 1
            assert reviews[0].reviewer_user_id == reviewer_id
    finally:
        app.dependency_overrides.clear()
        Base.metadata.drop_all(bind=engine)
        engine.dispose()


def test_author_cannot_review_own_source_even_with_review_permission():
    client, engine, factory, role_ids = setup_client()
    try:
        author_headers, author_id = create_user(
            client, factory, role_ids, "editor-source-author@example.com", "editor_in_chief"
        )
        article_id = create_article(factory, author_id, "source-author-review-denied")
        source_id = add_source(client, author_headers, article_id)

        response = client.post(
            f"/api/news/{article_id}/sources/{source_id}/review",
            headers=author_headers,
            json={
                "decision": "verified",
                "review_method": "official_record",
                "evidence_note": "This would be an independent verification note, but the author must not review their own source.",
            },
        )
        assert response.status_code == 403
    finally:
        app.dependency_overrides.clear()
        Base.metadata.drop_all(bind=engine)
        engine.dispose()


def test_reader_cannot_change_source_lifecycle_and_manager_response_is_redacted():
    client, engine, factory, role_ids = setup_client()
    try:
        author_headers, author_id = create_user(
            client, factory, role_ids, "source-life-author@example.com", "section_editor"
        )
        manager_headers, _ = create_user(
            client, factory, role_ids, "source-life-manager@example.com", "section_editor"
        )
        reader_headers, _ = create_user(
            client, factory, role_ids, "source-life-reader@example.com", "reader"
        )
        article_id = create_article(factory, author_id, "source-lifecycle-update")
        source_id = add_source(client, author_headers, article_id)

        denied = client.patch(
            f"/api/news/{article_id}/sources/{source_id}/lifecycle",
            headers=reader_headers,
            json={
                "lifecycle_status": "archived",
                "reason": "The source record is no longer required for this editorial version.",
            },
        )
        assert denied.status_code == 403

        updated = client.patch(
            f"/api/news/{article_id}/sources/{source_id}/lifecycle",
            headers=manager_headers,
            json={
                "lifecycle_status": "archived",
                "reason": "The source record is retained for audit but should no longer support current reporting.",
            },
        )
        assert updated.status_code == 200, updated.text
        assert updated.json()["lifecycle_status"] == "archived"
        assert updated.json()["is_redacted"] is True
        assert updated.json()["url"] is None

        with factory() as db:
            source = db.get(NewsSource, source_id)
            assert source is not None
            assert source.lifecycle_status == "archived"
    finally:
        app.dependency_overrides.clear()
        Base.metadata.drop_all(bind=engine)
        engine.dispose()


def test_anonymous_source_is_always_redacted_to_non_owner_and_confidentiality_values_are_validated():
    client, engine, factory, role_ids = setup_client()
    try:
        author_headers, author_id = create_user(
            client, factory, role_ids, "anonymous-source-author@example.com", "section_editor"
        )
        colleague_headers, _ = create_user(
            client, factory, role_ids, "anonymous-source-colleague@example.com", "section_editor"
        )
        article_id = create_article(factory, author_id, "anonymous-source-story")
        source_id = add_source(client, author_headers, article_id, "anonymous")

        detail = client.get(f"/api/news/{article_id}/editorial-detail", headers=colleague_headers)
        assert detail.status_code == 200
        item = next(source for source in detail.json()["sources"] if source["id"] == source_id)
        assert item["title"] == "[منبع ناشناس]"
        assert item["url"] is None

        invalid = client.post(
            f"/api/news/{article_id}/sources",
            headers=author_headers,
            json={
                "title": "Invalid source confidentiality",
                "url": "https://source.example.org",
                "source_type": "document",
                "confidentiality_level": "secret-but-not-supported",
            },
        )
        assert invalid.status_code == 422
    finally:
        app.dependency_overrides.clear()
        Base.metadata.drop_all(bind=engine)
        engine.dispose()
