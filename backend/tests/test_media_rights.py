from datetime import datetime, timedelta, timezone

import pytest
from fastapi import HTTPException
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app.media_rights import _allowed, _https, _validate_clear, ensure_version_media_rights, public_media_for_version
from app.models import Base, MediaAsset, NewsArticle, NewsMediaAttachment, NewsVersion, User


def setup_database():
    engine = create_engine("sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool)
    factory = sessionmaker(bind=engine, autoflush=False, autocommit=False)
    Base.metadata.create_all(bind=engine)
    return engine, factory


def seed_story(db):
    author = User(email="rights-author@example.test", password_hash="not-used", role="reporter")
    db.add(author)
    db.flush()
    article = NewsArticle(
        slug="rights-controlled-story", title="Rights-controlled story", subtitle=None,
        summary="A public summary for the media-rights test.",
        body="A sufficiently long body for a published article test.",
        category_id=None, author_user_id=author.id, status="published",
        current_version_number=1, published_version_number=1,
        published_at=datetime.now(timezone.utc),
    )
    db.add(article)
    db.flush()
    version = NewsVersion(
        article_id=article.id, version_number=1, title=article.title,
        subtitle=None, summary=article.summary, body=article.body,
        content_type="news", edit_note="rights test", created_by_user_id=author.id,
    )
    db.add(version)
    db.flush()
    return article, author


def build_asset(*, status="pending", license_code="cc_by_4_0", uses=None, expiry=None, attribution="Photo: Creator / Owner, CC BY 4.0"):
    return MediaAsset(
        title="Licensed photograph", media_type="image",
        storage_url="https://cdn.example.test/photo.jpg",
        origin_url="https://source.example.test/original",
        creator_name="Photographer Example", rights_holder="Example Press Agency",
        license_code=license_code, license_url="https://creativecommons.org/licenses/by/4.0/",
        permitted_uses=uses if uses is not None else ["web"],
        publication_restrictions="No misleading cropping.",
        required_attribution=attribution,
        evidence_url="https://source.example.test/permission-record",
        rights_status=status, rights_expires_at=expiry, is_active=True,
    )


def test_pending_media_blocks_publication_and_is_not_public_until_cleared():
    engine, factory = setup_database()
    try:
        with factory() as db:
            article, author = seed_story(db)
            asset = build_asset()
            db.add(asset)
            db.flush()
            db.add(NewsMediaAttachment(
                asset_id=asset.id, article_id=article.id, version_number=1,
                usage_context="web", alt_text="City square from above",
                caption="City square in the morning", display_order=0,
                attached_by_user_id=author.id,
            ))
            db.commit()
            with pytest.raises(HTTPException) as pending:
                ensure_version_media_rights(db, article)
            assert pending.value.status_code == 409
            assert public_media_for_version(db, article.id, 1) == []

            asset.rights_status = "cleared"
            asset.rights_verified_at = datetime.now(timezone.utc)
            db.commit()
            ensure_version_media_rights(db, article)
            published = public_media_for_version(db, article.id, 1)
            assert len(published) == 1
            assert published[0].attribution.startswith("Photo:")
            assert str(published[0].media_url) == "https://cdn.example.test/photo.jpg"
            assert not hasattr(published[0], "evidence_url")
            assert not hasattr(published[0], "rights_review_note")
    finally:
        Base.metadata.drop_all(bind=engine)
        engine.dispose()


def test_expiry_usage_and_noncommercial_restrictions_are_enforced():
    now = datetime.now(timezone.utc)
    valid = build_asset(status="cleared")
    assert _allowed(valid, "web", now) is True
    assert _allowed(valid, "print", now) is False
    valid.rights_expires_at = now - timedelta(seconds=1)
    assert _allowed(valid, "web", now) is False

    noncommercial = build_asset(status="cleared", license_code="cc_by_nc_4_0", uses=["web", "archive"])
    assert _allowed(noncommercial, "web", now) is False
    assert _allowed(noncommercial, "archive", now) is True


def test_clearance_rejects_unknown_rights_missing_attribution_and_missing_evidence():
    unknown = build_asset(license_code="unknown")
    with pytest.raises(HTTPException) as unknown_error:
        _validate_clear(unknown, None)
    assert unknown_error.value.status_code == 422

    missing_attribution = build_asset(attribution=None)
    with pytest.raises(HTTPException):
        _validate_clear(missing_attribution, None)

    missing_evidence = build_asset(license_code="editorial_permission")
    missing_evidence.origin_url = None
    missing_evidence.license_url = None
    missing_evidence.evidence_url = None
    with pytest.raises(HTTPException):
        _validate_clear(missing_evidence, None)


def test_media_urls_must_use_https():
    assert _https("https://cdn.example.test/file.jpg", "storage_url").startswith("https://")
    with pytest.raises(HTTPException) as insecure:
        _https("http://127.0.0.1:8000/file.jpg", "storage_url")
    assert insecure.value.status_code == 422
