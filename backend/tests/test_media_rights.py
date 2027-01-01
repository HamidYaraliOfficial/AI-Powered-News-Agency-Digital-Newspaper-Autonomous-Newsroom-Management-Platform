from datetime import datetime, timedelta, timezone
from io import BytesIO

import pytest
from fastapi import HTTPException
from fastapi.testclient import TestClient
from PIL import Image
from sqlalchemy import create_engine, select
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app.config import settings
from app.database import get_db
from app.main import app
from app.media_rights import (
    _allowed, _detect_upload_signature, _https, _normalize_image, _safe_original_filename,
    _validate_clear, _validate_pdf_container, ensure_version_media_rights, public_media_for_version,
)
from app.models import (
    Base, MediaAsset, NewsArticle, NewsMediaAttachment, NewsVersion, Permission,
    Role, RolePermission, User,
)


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


def _png_bytes() -> bytes:
    output = BytesIO()
    Image.new("RGB", (4, 4), (30, 80, 120)).save(output, format="PNG")
    return output.getvalue()


def _media_manager_client(factory):
    def override_get_db():
        db = factory()
        try:
            yield db
        finally:
            db.close()

    app.dependency_overrides[get_db] = override_get_db
    client = TestClient(app)
    email = "media-upload-manager@example.com"
    password = "a-long-media-upload-manager-password"
    registered = client.post("/api/auth/register", json={"email": email, "password": password})
    assert registered.status_code == 201, registered.text
    with factory() as db:
        user = db.scalar(select(User).where(User.email == email))
        role = db.scalar(select(Role).where(Role.slug == "section_editor"))
        if role is None:
            role = Role(
                slug="section_editor",
                display_name="Section Editor",
                description="Media upload test role",
                is_system=True,
                is_active=True,
            )
            db.add(role)
            db.flush()
        permission = db.scalar(select(Permission).where(Permission.slug == "media.manage"))
        if permission is None:
            permission = Permission(
                slug="media.manage",
                resource="media",
                action="manage",
                description="Manage media assets",
            )
            db.add(permission)
            db.flush()
        if db.get(RolePermission, (role.id, permission.id)) is None:
            db.add(RolePermission(role_id=role.id, permission_id=permission.id))
        user.role = "section_editor"
        db.commit()
    login = client.post("/api/auth/login", json={"email": email, "password": password})
    assert login.status_code == 200, login.text
    return client, {"Authorization": f"Bearer {login.json()['access_token']}"}


def test_upload_signature_allowlist_and_safe_original_filename():
    assert _detect_upload_signature("front.png", b"\x89PNG\r\n\x1a\nrest")[0] == "image"
    assert _detect_upload_signature("movie.mp4", b"0000ftypisom")[0] == "video"
    assert _detect_upload_signature("rights.pdf", b"%PDF-1.7\n")[0] == "document"
    with pytest.raises(HTTPException) as bad_pdf:
        _detect_upload_signature("rights.pdf", b"<html>not a PDF</html>")
    assert bad_pdf.value.status_code == 415
    assert _safe_original_filename(r"../../private\report.png") == "report.png"
    with pytest.raises(HTTPException) as bad:
        _detect_upload_signature("invoice.svg", b"<svg>")
    assert bad.value.status_code == 415
    with pytest.raises(HTTPException):
        _detect_upload_signature("front.png", b"MZ\x00\x00")


def test_pdf_container_validation_requires_header_and_end_marker(tmp_path):
    valid = tmp_path / "valid.pdf"
    valid.write_bytes(b"%PDF-1.7\n1 0 obj\n<<>>\nendobj\n%%EOF\n")
    _validate_pdf_container(valid)

    invalid_header = tmp_path / "invalid-header.pdf"
    invalid_header.write_bytes(b"<html>not a PDF document</html>\n%%EOF\n")
    with pytest.raises(HTTPException) as bad_header:
        _validate_pdf_container(invalid_header)
    assert bad_header.value.status_code == 415

    missing_eof = tmp_path / "missing-eof.pdf"
    missing_eof.write_bytes(b"%PDF-1.7\n1 0 obj\n<<>>\nendobj\n")
    with pytest.raises(HTTPException) as bad_trailer:
        _validate_pdf_container(missing_eof)
    assert bad_trailer.value.status_code == 415


def test_image_normalization_reencodes_without_preserving_exif(tmp_path):
    source = tmp_path / "source.png"
    destination = tmp_path / "clean.webp"
    source.write_bytes(_png_bytes())
    mime, extension = _normalize_image(source, destination)
    assert mime == "image/webp"
    assert extension == "webp"
    with Image.open(destination) as normalized:
        assert normalized.format == "WEBP"
        assert normalized.size == (4, 4)
        assert not normalized.getexif()


def test_uploaded_media_is_not_allowed_before_clean_scan_and_after_failed_scan():
    uploaded = MediaAsset(
        title="Uploaded image",
        media_type="image",
        storage_url="/api/media-assets/asset-id/content",
        upload_source="uploaded",
        storage_key="a" * 32 + ".webp",
        detected_mime_type="image/webp",
        sha256_digest="b" * 64,
        file_size_bytes=100,
        scan_status="failed",
        creator_name="Creator",
        rights_holder="Owner",
        license_code="cc0",
        permitted_uses=["web"],
        rights_status="cleared",
        is_active=True,
    )
    assert _allowed(uploaded, "web") is False
    uploaded.scan_status = "clean"
    assert _allowed(uploaded, "web") is True


def test_upload_endpoint_scans_and_stores_outside_webroot_then_public_serving_requires_published_rights(tmp_path, monkeypatch):
    engine, factory = setup_database()
    try:
        monkeypatch.setattr(settings, "media_storage_root", str(tmp_path / "private-media"))
        monkeypatch.setattr(settings, "media_upload_max_bytes", 1024 * 1024)
        monkeypatch.setattr(settings, "clamd_host", "clamav.test")
        import app.media_rights as media_rights
        monkeypatch.setattr(media_rights, "_scan_with_clamd", lambda path: "ClamAV-test")

        client, headers = _media_manager_client(factory)
        payload = _png_bytes()
        response = client.post(
            "/api/media-assets/upload",
            headers=headers,
            data={
                "title": "Uploaded editorial photograph",
                "media_type": "image",
                "creator_name": "Test Photographer",
                "rights_holder": "Test Agency",
                "license_code": "cc0",
                "permitted_uses": "web",
                "required_attribution": "",
            },
            files={"file": ("cover.png", payload, "image/png")},
        )
        assert response.status_code == 201, response.text
        asset_data = response.json()
        assert asset_data["upload_source"] == "uploaded"
        assert asset_data["scan_status"] == "clean"
        assert asset_data["scan_engine"] == "ClamAV-test"
        assert len(asset_data["sha256_digest"]) == 64
        assert asset_data["file_size_bytes"] > 0
        assert asset_data["storage_url"].startswith("/api/media-assets/")
        assert asset_data["rights_status"] == "pending"
        assert asset_data["storage_key"] not in asset_data["storage_url"]
        stored_path = tmp_path / "private-media" / "objects" / asset_data["storage_key"]
        assert stored_path.is_file()
        assert stored_path.stat().st_mode & 0o777 == 0o600

        hidden = client.get(asset_data["storage_url"])
        assert hidden.status_code == 404

        with factory() as db:
            article, author = seed_story(db)
            asset = db.get(MediaAsset, asset_data["id"])
            asset.rights_status = "cleared"
            asset.rights_verified_at = datetime.now(timezone.utc)
            asset.reviewed_by_user_id = author.id
            db.add(NewsMediaAttachment(
                asset_id=asset.id,
                article_id=article.id,
                version_number=1,
                usage_context="web",
                alt_text="Editorial photograph",
                caption="A test image",
                display_order=0,
                attached_by_user_id=author.id,
            ))
            db.commit()

        public_file = client.get(asset_data["storage_url"])
        assert public_file.status_code == 200, public_file.text
        assert public_file.headers["content-type"] == "image/webp"
        assert public_file.headers["x-content-type-options"] == "nosniff"
        assert public_file.headers["cache-control"] == "no-store"
        assert public_file.content[:4] == b"RIFF"
        assert public_file.headers["content-disposition"].startswith("inline;")
    finally:
        app.dependency_overrides.clear()
        Base.metadata.drop_all(bind=engine)
        engine.dispose()


def test_upload_fails_closed_when_clamav_is_unavailable(tmp_path, monkeypatch):
    engine, factory = setup_database()
    try:
        monkeypatch.setattr(settings, "media_storage_root", str(tmp_path / "private-media"))
        monkeypatch.setattr(settings, "media_upload_max_bytes", 1024 * 1024)
        monkeypatch.setattr(settings, "clamd_host", None)
        client, headers = _media_manager_client(factory)
        response = client.post(
            "/api/media-assets/upload",
            headers=headers,
            data={
                "title": "Upload without AV",
                "media_type": "image",
                "creator_name": "Test Photographer",
                "rights_holder": "Test Agency",
                "license_code": "cc0",
                "permitted_uses": "web",
            },
            files={"file": ("cover.png", _png_bytes(), "image/png")},
        )
        assert response.status_code == 503
        with factory() as db:
            assert db.scalar(select(MediaAsset.id)) is None
        quarantine = tmp_path / "private-media" / "quarantine"
        assert not quarantine.exists() or list(quarantine.iterdir()) == []
    finally:
        app.dependency_overrides.clear()
        Base.metadata.drop_all(bind=engine)
        engine.dispose()



def test_pdf_document_upload_is_scanned_quarantined_and_served_as_attachment(tmp_path, monkeypatch):
    engine, factory = setup_database()
    try:
        monkeypatch.setattr(settings, "media_storage_root", str(tmp_path / "private-media"))
        monkeypatch.setattr(settings, "media_upload_max_bytes", 1024 * 1024)
        monkeypatch.setattr(settings, "clamd_host", "clamav.test")
        import app.media_rights as media_rights
        monkeypatch.setattr(media_rights, "_scan_with_clamd", lambda path: "ClamAV-test")

        client, headers = _media_manager_client(factory)
        payload = (
            b"%PDF-1.7\n"
            b"1 0 obj\n<< /Type /Catalog >>\nendobj\n"
            b"trailer\n<< /Root 1 0 R >>\n"
            b"%%EOF\n"
        )
        response = client.post(
            "/api/media-assets/upload",
            headers=headers,
            data={
                "title": "Licensed research report",
                "media_type": "document",
                "creator_name": "Research Institute",
                "rights_holder": "Research Institute",
                "license_code": "direct_permission",
                "origin_url": "https://research.example.test/report",
                "evidence_url": "https://research.example.test/permission",
                "permitted_uses": "web",
            },
            files={"file": ("research-report.pdf", payload, "application/pdf")},
        )
        assert response.status_code == 201, response.text
        asset_data = response.json()
        assert asset_data["media_type"] == "document"
        assert asset_data["detected_mime_type"] == "application/pdf"
        assert asset_data["scan_status"] == "clean"
        assert asset_data["scan_engine"] == "ClamAV-test"
        assert asset_data["storage_key"].endswith(".pdf")
        assert asset_data["storage_url"].startswith("/api/media-assets/")
        stored_path = tmp_path / "private-media" / "objects" / asset_data["storage_key"]
        assert stored_path.read_bytes() == payload
        assert stored_path.stat().st_mode & 0o777 == 0o600

        # A malware-clean document is still private until its rights are cleared
        # and it is attached to the exact published story version.
        hidden = client.get(asset_data["storage_url"])
        assert hidden.status_code == 404

        with factory() as db:
            article, reviewer = seed_story(db)
            asset = db.get(MediaAsset, asset_data["id"])
            assert asset is not None
            asset.rights_status = "cleared"
            asset.rights_verified_at = datetime.now(timezone.utc)
            asset.reviewed_by_user_id = reviewer.id
            db.add(NewsMediaAttachment(
                asset_id=asset.id,
                article_id=article.id,
                version_number=1,
                usage_context="web",
                alt_text=None,
                caption="Licensed supporting report",
                display_order=0,
                attached_by_user_id=reviewer.id,
            ))
            db.commit()

        public_file = client.get(asset_data["storage_url"])
        assert public_file.status_code == 200, public_file.text
        assert public_file.headers["content-type"] == "application/pdf"
        assert public_file.headers["content-disposition"].startswith("attachment;")
        assert public_file.headers["x-content-type-options"] == "nosniff"
        assert "sandbox" in public_file.headers["content-security-policy"]
        assert public_file.content.startswith(b"%PDF-1.7")
    finally:
        app.dependency_overrides.clear()
        Base.metadata.drop_all(bind=engine)
        engine.dispose()
