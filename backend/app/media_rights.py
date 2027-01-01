from datetime import datetime, timezone
import hashlib
import os
from pathlib import Path
import re
import socket
import struct
import uuid
import warnings
from typing import Any
from urllib.parse import urlsplit

from fastapi import APIRouter, Depends, File, Form, HTTPException, Query, Request, UploadFile, status
from fastapi.responses import FileResponse
from PIL import Image, ImageOps, UnidentifiedImageError
from sqlalchemy import and_, desc, func, select
from sqlalchemy.orm import Session

from app.audit_service import add_audit_event
from app.config import settings
from app.database import get_db
from app.dependencies import require_permissions
from app.models import MediaAsset, MediaRightsEvent, NewsArticle, NewsMediaAttachment, NewsVersion, User, utc_now
from app.rbac_service import active_permission_slugs
from app.rate_limit import enforce_rate_limit
from app.schemas import MediaAssetAdminResponse, MediaAssetAttachmentResponse, MediaAssetCreateRequest, MediaAssetListResponse, MediaAssetUpdateRequest, MediaAttachmentRequest, MediaRightsEventResponse, MediaRightsReviewRequest, PublishedMediaAssetResponse


router = APIRouter(tags=["media-rights"])
READ = "media.read"
MANAGE = "media.manage"
REVIEW = "media.review"
EDITABLE_STATES = {"draft", "revision_required", "rejected", "correction_draft", "correction_revision_required", "correction_rejected"}
ATTRIBUTION_LICENSES = {"cc_by_4_0", "cc_by_sa_4_0", "cc_by_nc_4_0", "cc_by_nd_4_0", "cc_by_nc_sa_4_0"}
NONCOMMERCIAL_LICENSES = {"cc_by_nc_4_0", "cc_by_nc_sa_4_0"}


def _utc(value: datetime | None) -> datetime | None:
    if value is None:
        return None
    return value.replace(tzinfo=timezone.utc) if value.tzinfo is None else value.astimezone(timezone.utc)


def _https(value: Any, field: str) -> str | None:
    if value is None:
        return None
    url = str(value)
    if urlsplit(url).scheme.lower() != "https":
        raise HTTPException(status_code=422, detail=f"{field} must use HTTPS")
    return url


def _event(db: Session, asset: MediaAsset, user: User, kind: str, **kwargs: Any) -> None:
    db.add(MediaRightsEvent(
        asset_id=asset.id, actor_user_id=user.id, event_type=kind,
        from_status=kwargs.get("from_status"), to_status=kwargs.get("to_status"),
        note=kwargs.get("note"), changed_fields=kwargs.get("changed_fields", []), created_at=utc_now(),
    ))


def _allowed(asset: MediaAsset, usage: str, now: datetime | None = None) -> bool:
    current = now or utc_now()
    expiry = _utc(asset.rights_expires_at)
    if asset.license_code in NONCOMMERCIAL_LICENSES and usage not in {"archive", "internal"}:
        return False
    if asset.upload_source == "uploaded" and asset.scan_status != "clean":
        return False
    return bool(
        asset.is_active and asset.rights_status == "cleared"
        and (expiry is None or expiry > current)
        and usage in (asset.permitted_uses or [])
        and asset.license_code not in {"unknown", "all_rights_reserved"}
        and (asset.license_code not in ATTRIBUTION_LICENSES or bool((asset.required_attribution or "").strip()))
    )


def _response(db: Session, asset: MediaAsset) -> MediaAssetAdminResponse:
    links = db.execute(select(NewsMediaAttachment, NewsArticle)
        .join(NewsArticle, NewsArticle.id == NewsMediaAttachment.article_id)
        .where(NewsMediaAttachment.asset_id == asset.id)
        .order_by(NewsMediaAttachment.created_at.desc()).limit(100)).all()
    history = db.scalars(select(MediaRightsEvent).where(MediaRightsEvent.asset_id == asset.id)
        .order_by(desc(MediaRightsEvent.created_at), desc(MediaRightsEvent.id)).limit(100)).all()
    expiry = _utc(asset.rights_expires_at)
    effective = "expired" if asset.rights_status == "cleared" and expiry and expiry <= utc_now() else asset.rights_status
    return MediaAssetAdminResponse(
        id=asset.id,title=asset.title,media_type=asset.media_type,storage_url=asset.storage_url,
        origin_url=asset.origin_url,upload_source=asset.upload_source,storage_key=asset.storage_key,
        original_filename=asset.original_filename,detected_mime_type=asset.detected_mime_type,
        sha256_digest=asset.sha256_digest,file_size_bytes=asset.file_size_bytes,
        scan_status=asset.scan_status,scan_engine=asset.scan_engine,scanned_at=asset.scanned_at,
        creator_name=asset.creator_name,rights_holder=asset.rights_holder,
        license_code=asset.license_code,license_url=asset.license_url,permitted_uses=asset.permitted_uses or [],
        publication_restrictions=asset.publication_restrictions,required_attribution=asset.required_attribution,
        evidence_url=asset.evidence_url,rights_status=effective,rights_expires_at=asset.rights_expires_at,
        rights_verified_at=asset.rights_verified_at,rights_review_note=asset.rights_review_note,
        reviewed_by_user_id=asset.reviewed_by_user_id,is_active=asset.is_active,created_at=asset.created_at,
        attachments=[MediaAssetAttachmentResponse(id=a.id,article_slug=article.slug,version_number=a.version_number,
            usage_context=a.usage_context,alt_text=a.alt_text,caption=a.caption,display_order=a.display_order,created_at=a.created_at)
            for a,article in links],
        history=[MediaRightsEventResponse(id=e.id,actor_user_id=e.actor_user_id,event_type=e.event_type,
            from_status=e.from_status,to_status=e.to_status,note=e.note,changed_fields=e.changed_fields or [],created_at=e.created_at)
            for e in history],
    )


def _article_for_attachment(db: Session, slug: str, version: int, usage: str, user: User) -> NewsArticle:
    row = db.execute(select(NewsArticle, NewsVersion).join(
        NewsVersion, and_(NewsVersion.article_id == NewsArticle.id, NewsVersion.version_number == version)
    ).where(NewsArticle.slug == slug)).first()
    if not row:
        raise HTTPException(status_code=404, detail="Article version not found")
    article, _ = row
    if article.status not in EDITABLE_STATES or article.current_version_number != version:
        raise HTTPException(status_code=409, detail="Media can only be attached to the current editable article version")
    scopes = active_permission_slugs(db, user)
    if article.author_user_id != user.id and "news.edit_any" not in scopes and "news.publish" not in scopes:
        raise HTTPException(status_code=403, detail="You may only attach media to your own draft")
    return article


def _validate_clear(asset: MediaAsset, expiry: datetime | None) -> None:
    if asset.upload_source == "uploaded" and asset.scan_status != "clean":
        raise HTTPException(status_code=422, detail="Uploaded media cannot be rights-cleared until a clean malware scan is recorded")
    if asset.license_code in {"unknown", "all_rights_reserved"}:
        raise HTTPException(status_code=422, detail="Unknown or all-rights-reserved media cannot be cleared")
    if not asset.permitted_uses:
        raise HTTPException(status_code=422, detail="At least one permitted use is required")
    if not (asset.origin_url or asset.license_url or asset.evidence_url):
        raise HTTPException(status_code=422, detail="Source, licence or permission evidence URL is required")
    if asset.license_code in ATTRIBUTION_LICENSES and not (asset.required_attribution or "").strip():
        raise HTTPException(status_code=422, detail="This licence requires attribution text")
    if asset.license_code == "custom" and not asset.license_url:
        raise HTTPException(status_code=422, detail="Custom licence URL is required")
    if _utc(expiry) is not None and _utc(expiry) <= utc_now():
        raise HTTPException(status_code=422, detail="Rights expiry must be in the future")


@router.get("/api/media-assets", response_model=MediaAssetListResponse)
def list_assets(rights_status: str | None = Query(default=None, alias="status"),
    media_type: str | None = None, limit: int = Query(50, ge=1, le=100), offset: int = Query(0, ge=0),
    db: Session = Depends(get_db), user: User = Depends(require_permissions(READ))) -> MediaAssetListResponse:
    stmt = select(MediaAsset)
    count = select(func.count(MediaAsset.id))
    if rights_status:
        if rights_status not in {"pending","cleared","restricted","disputed","rejected","expired"}:
            raise HTTPException(status_code=422, detail="Invalid status")
        cond = and_(MediaAsset.rights_status == "cleared", MediaAsset.rights_expires_at.is_not(None),
            MediaAsset.rights_expires_at <= utc_now()) if rights_status == "expired" else MediaAsset.rights_status == rights_status
        stmt, count = stmt.where(cond), count.where(cond)
    if media_type:
        if media_type not in {"image","video","audio","document","illustration","infographic","other"}:
            raise HTTPException(status_code=422, detail="Invalid media type")
        stmt, count = stmt.where(MediaAsset.media_type == media_type), count.where(MediaAsset.media_type == media_type)
    total = int(db.scalar(count) or 0)
    rows = db.scalars(stmt.order_by(desc(MediaAsset.updated_at)).offset(offset).limit(limit)).all()
    return MediaAssetListResponse(items=[_response(db,x) for x in rows],total=total,limit=limit,offset=offset)


@router.post("/api/media-assets", response_model=MediaAssetAdminResponse, status_code=status.HTTP_201_CREATED)
def create_asset(payload: MediaAssetCreateRequest, request: Request,
    db: Session = Depends(get_db), user: User = Depends(require_permissions(MANAGE))) -> MediaAssetAdminResponse:
    if (payload.article_slug is None) != (payload.version_number is None):
        raise HTTPException(status_code=422, detail="article_slug and version_number must be supplied together")
    if payload.media_type in {"image","illustration","infographic"} and payload.article_slug and not (payload.alt_text or "").strip():
        raise HTTPException(status_code=422, detail="Alt text is required for visual media attached to an article")
    article = _article_for_attachment(db,payload.article_slug,payload.version_number,payload.usage_context,user) if payload.article_slug else None
    asset = MediaAsset(
        title=payload.title.strip(),media_type=payload.media_type,storage_url=_https(payload.storage_url,"storage_url") or "",
        origin_url=_https(payload.origin_url,"origin_url"),creator_name=payload.creator_name.strip(),rights_holder=payload.rights_holder.strip(),
        license_code=payload.license_code,license_url=_https(payload.license_url,"license_url"),
        permitted_uses=list(dict.fromkeys(payload.permitted_uses)),publication_restrictions=payload.publication_restrictions,
        required_attribution=payload.required_attribution,evidence_url=_https(payload.evidence_url,"evidence_url"),
        rights_status="pending",rights_expires_at=payload.rights_expires_at,created_by_user_id=user.id,updated_by_user_id=user.id,
        upload_source="external",scan_status="not_applicable",
    )
    db.add(asset); db.flush()
    _event(db,asset,user,"created",to_status="pending",changed_fields=["all_rights_metadata"])
    if article and payload.version_number:
        db.add(NewsMediaAttachment(asset_id=asset.id,article_id=article.id,version_number=payload.version_number,
            usage_context=payload.usage_context,alt_text=payload.alt_text,caption=payload.caption,
            display_order=payload.display_order,attached_by_user_id=user.id))
        _event(db,asset,user,"attached",note=f"{article.slug} version {payload.version_number}")
    add_audit_event(db,action="media_asset.created",resource_type="media_asset",resource_id=asset.id,
        actor_user_id=user.id,metadata={"media_type":asset.media_type,"rights_status":"pending","attached":bool(article)},
        request_id=getattr(request.state,"request_id",None))
    db.commit(); db.refresh(asset)
    return _response(db,asset)


@router.post("/api/media-assets/{asset_id}/attachments", response_model=MediaAssetAdminResponse)
def attach_asset(asset_id: str,payload: MediaAttachmentRequest,request: Request,
    db: Session = Depends(get_db),user: User = Depends(require_permissions(MANAGE))) -> MediaAssetAdminResponse:
    asset=db.get(MediaAsset,asset_id)
    if not asset or not asset.is_active: raise HTTPException(status_code=404,detail="Active media asset not found")
    article=_article_for_attachment(db,payload.article_slug,payload.version_number,payload.usage_context,user)
    if asset.media_type in {"image","illustration","infographic"} and not (payload.alt_text or "").strip():
        raise HTTPException(status_code=422,detail="Alt text is required for visual media")
    if db.scalar(select(NewsMediaAttachment.id).where(NewsMediaAttachment.asset_id==asset.id,
       NewsMediaAttachment.article_id==article.id,NewsMediaAttachment.version_number==payload.version_number)):
        raise HTTPException(status_code=409,detail="Asset already attached to this version")
    db.add(NewsMediaAttachment(asset_id=asset.id,article_id=article.id,version_number=payload.version_number,
        usage_context=payload.usage_context,alt_text=payload.alt_text,caption=payload.caption,
        display_order=payload.display_order,attached_by_user_id=user.id))
    _event(db,asset,user,"attached",note=f"{article.slug} version {payload.version_number}")
    add_audit_event(db,action="media_asset.attached",resource_type="media_asset",resource_id=asset.id,
        actor_user_id=user.id,metadata={"article_slug":article.slug,"version":payload.version_number,"usage_context":payload.usage_context},
        request_id=getattr(request.state,"request_id",None))
    db.commit(); db.refresh(asset); return _response(db,asset)


@router.patch("/api/media-assets/{asset_id}", response_model=MediaAssetAdminResponse)
def update_asset(asset_id: str,payload: MediaAssetUpdateRequest,request: Request,
    db: Session = Depends(get_db),user: User = Depends(require_permissions(MANAGE))) -> MediaAssetAdminResponse:
    asset=db.get(MediaAsset,asset_id)
    if not asset: raise HTTPException(status_code=404,detail="Media asset not found")
    changes=payload.model_dump(exclude_unset=True)
    if asset.upload_source == "uploaded" and "storage_url" in changes:
        raise HTTPException(status_code=422, detail="The storage URL of an uploaded object is immutable")
    non_nullable={"title","media_type","storage_url","creator_name","rights_holder","license_code","permitted_uses","is_active"}
    if any(k in changes and changes[k] is None for k in non_nullable):
        raise HTTPException(status_code=422,detail="Non-nullable fields cannot be null")
    rights_fields={"storage_url","origin_url","creator_name","rights_holder","license_code","license_url","permitted_uses",
        "publication_restrictions","required_attribution","evidence_url","rights_expires_at"}
    for field in ("storage_url","origin_url","license_url","evidence_url"):
        if field in changes: changes[field]=_https(changes[field],field)
    old=asset.rights_status
    invalidates=bool(rights_fields.intersection(changes))
    for k,v in changes.items(): setattr(asset,k,v.strip() if isinstance(v,str) and k not in {"storage_url","origin_url","license_url","evidence_url"} else v)
    if invalidates:
        asset.rights_status="pending"; asset.rights_verified_at=None; asset.reviewed_by_user_id=None; asset.rights_review_note=None
    asset.updated_by_user_id=user.id; asset.updated_at=utc_now()
    _event(db,asset,user,"metadata_updated",from_status=old,to_status=asset.rights_status,
        changed_fields=sorted(changes),note="Rights verification reset after rights-relevant metadata changed." if invalidates else None)
    add_audit_event(db,action="media_asset.updated",resource_type="media_asset",resource_id=asset.id,
        actor_user_id=user.id,metadata={"changed_fields":sorted(changes),"rights_review_reset":invalidates},
        request_id=getattr(request.state,"request_id",None))
    db.commit(); db.refresh(asset); return _response(db,asset)


@router.post("/api/media-assets/{asset_id}/review", response_model=MediaAssetAdminResponse)
def review_asset(asset_id: str,payload: MediaRightsReviewRequest,request: Request,
    db: Session = Depends(get_db),user: User = Depends(require_permissions(REVIEW))) -> MediaAssetAdminResponse:
    asset=db.get(MediaAsset,asset_id)
    if not asset: raise HTTPException(status_code=404,detail="Media asset not found")
    if not asset.is_active: raise HTTPException(status_code=409,detail="Inactive assets cannot be cleared")
    expiry=payload.rights_expires_at if "rights_expires_at" in payload.model_fields_set else asset.rights_expires_at
    if payload.decision=="cleared": _validate_clear(asset,expiry)
    elif not (payload.note or "").strip(): raise HTTPException(status_code=422,detail="A reason is required for restrictive decisions")
    old=asset.rights_status
    if "rights_expires_at" in payload.model_fields_set: asset.rights_expires_at=payload.rights_expires_at
    asset.rights_status=payload.decision; asset.rights_verified_at=utc_now() if payload.decision=="cleared" else None
    asset.reviewed_by_user_id=user.id; asset.rights_review_note=payload.note; asset.updated_by_user_id=user.id; asset.updated_at=utc_now()
    _event(db,asset,user,"rights_reviewed",from_status=old,to_status=asset.rights_status,note=payload.note)
    add_audit_event(db,action="media_asset.rights_reviewed",resource_type="media_asset",resource_id=asset.id,
        actor_user_id=user.id,metadata={"from_status":old,"to_status":asset.rights_status},
        request_id=getattr(request.state,"request_id",None))
    db.commit(); db.refresh(asset); return _response(db,asset)


@router.delete("/api/media-assets/{asset_id}", response_model=MediaAssetAdminResponse)
def deactivate_asset(asset_id: str,request: Request,db: Session = Depends(get_db),
    user: User = Depends(require_permissions(MANAGE))) -> MediaAssetAdminResponse:
    asset=db.get(MediaAsset,asset_id)
    if not asset: raise HTTPException(status_code=404,detail="Media asset not found")
    asset.is_active=False; asset.updated_by_user_id=user.id; asset.updated_at=utc_now()
    _event(db,asset,user,"deactivated",from_status=asset.rights_status,to_status=asset.rights_status)
    add_audit_event(db,action="media_asset.deactivated",resource_type="media_asset",resource_id=asset.id,
        actor_user_id=user.id,metadata={"rights_status":asset.rights_status},request_id=getattr(request.state,"request_id",None))
    db.commit(); db.refresh(asset); return _response(db,asset)




ALLOWED_MEDIA_USAGES = {"web", "print", "social", "newsletter", "broadcast", "archive", "internal"}
ALLOWED_UPLOAD_LICENSES = {
    "public_domain", "cc0", "cc_by_4_0", "cc_by_sa_4_0", "cc_by_nc_4_0",
    "cc_by_nd_4_0", "cc_by_nc_sa_4_0", "editorial_permission",
    "direct_permission", "all_rights_reserved", "custom", "unknown",
}
MAX_IMAGE_PIXELS = 30_000_000
IMAGE_EXTENSIONS = {".jpg", ".jpeg", ".png", ".webp"}
VIDEO_EXTENSIONS = {".mp4"}
AUDIO_EXTENSIONS = {".mp3", ".wav"}
DOCUMENT_EXTENSIONS = {".pdf"}


def _safe_original_filename(value: str | None) -> str:
    raw = (value or "upload").replace("\\", "/").split("/")[-1]
    raw = re.sub(r"[\x00-\x1f\x7f]", "", raw)
    safe = re.sub(r"[^A-Za-z0-9._ -]", "_", raw).strip(" .")
    return (safe or "upload")[:180]


def _detect_upload_signature(filename: str, header: bytes) -> tuple[str, str, str]:
    suffix = Path(filename).suffix.lower()
    if header.startswith(b"\xff\xd8\xff") and suffix in {".jpg", ".jpeg"}:
        return "image", "image/jpeg", "jpg"
    if header.startswith(b"\x89PNG\r\n\x1a\n") and suffix == ".png":
        return "image", "image/png", "png"
    if len(header) >= 12 and header[:4] == b"RIFF" and header[8:12] == b"WEBP" and suffix == ".webp":
        return "image", "image/webp", "webp"
    if len(header) >= 12 and header[4:8] == b"ftyp" and suffix == ".mp4":
        return "video", "video/mp4", "mp4"
    if (header.startswith(b"ID3") or (len(header) >= 2 and header[0] == 0xFF and header[1] & 0xE0 == 0xE0)) and suffix == ".mp3":
        return "audio", "audio/mpeg", "mp3"
    if len(header) >= 12 and header[:4] == b"RIFF" and header[8:12] == b"WAVE" and suffix == ".wav":
        return "audio", "audio/wav", "wav"
    if header.startswith(b"%PDF-") and suffix == ".pdf":
        return "document", "application/pdf", "pdf"
    raise HTTPException(status_code=415, detail="File extension and binary signature are not in the supported media allow-list")


def _validate_pdf_container(path: Path) -> None:
    """Apply cheap structural checks before malware scanning; PDFs are never rendered inline."""
    size = path.stat().st_size
    if size < 16:
        raise HTTPException(status_code=415, detail="PDF file is too small to be valid")
    with path.open("rb") as source:
        header = source.read(16)
        source.seek(max(0, size - 4096))
        trailer = source.read(4096)
    if not re.match(rb"%PDF-(?:1\.[0-7]|2\.0)", header):
        raise HTTPException(status_code=415, detail="PDF header is invalid")
    if b"%%EOF" not in trailer:
        raise HTTPException(status_code=415, detail="PDF end marker is missing")



def _normalize_image(source: Path, destination: Path) -> tuple[str, str]:
    try:
        with warnings.catch_warnings():
            warnings.simplefilter("error", Image.DecompressionBombWarning)
            with Image.open(source) as image:
                if image.format not in {"JPEG", "PNG", "WEBP"}:
                    raise HTTPException(status_code=415, detail="Unsupported image format")
                if image.width <= 0 or image.height <= 0 or image.width * image.height > MAX_IMAGE_PIXELS:
                    raise HTTPException(status_code=413, detail="Image dimensions exceed the safe processing limit")
                image.load()
                transposed = ImageOps.exif_transpose(image)
                has_alpha = "A" in transposed.getbands()
                mode = "RGBA" if has_alpha else "RGB"
                clean = Image.new(mode, transposed.size)
                clean.paste(transposed.convert(mode))
                clean.save(destination, format="WEBP", quality=88, method=6)
        os.chmod(destination, 0o600)
        return "image/webp", "webp"
    except (Image.DecompressionBombError, Image.DecompressionBombWarning):
        raise HTTPException(status_code=413, detail="Image dimensions exceed the safe processing limit")
    except (UnidentifiedImageError, OSError):
        raise HTTPException(status_code=415, detail="Image content could not be decoded safely")


def _scan_with_clamd(path: Path) -> str:
    if not settings.clamd_host:
        raise HTTPException(status_code=503, detail="Malware scanning is not configured; media upload is disabled")
    try:
        with socket.create_connection(
            (settings.clamd_host, settings.clamd_port),
            timeout=settings.clamd_timeout_seconds,
        ) as client:
            client.settimeout(settings.clamd_timeout_seconds)
            client.sendall(b"zINSTREAM\x00")
            with path.open("rb") as source:
                while True:
                    chunk = source.read(64 * 1024)
                    if not chunk:
                        break
                    client.sendall(struct.pack("!I", len(chunk)))
                    client.sendall(chunk)
            client.sendall(struct.pack("!I", 0))
            response = bytearray()
            while len(response) < 4096:
                chunk = client.recv(1024)
                if not chunk:
                    break
                response.extend(chunk)
                if b"\x00" in chunk:
                    break
    except (OSError, socket.timeout) as exc:
        raise HTTPException(status_code=503, detail="Malware scanning is unavailable; media upload failed closed") from exc
    result = bytes(response).rstrip(b"\x00").decode("utf-8", errors="replace")
    if "FOUND" in result:
        raise HTTPException(status_code=422, detail="Uploaded file was rejected by malware scanning")
    if not result.endswith(" OK"):
        raise HTTPException(status_code=503, detail="Malware scanner returned an invalid response; media upload failed closed")
    return "ClamAV"


def _file_sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as source:
        for chunk in iter(lambda: source.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


@router.post("/api/media-assets/upload", response_model=MediaAssetAdminResponse, status_code=status.HTTP_201_CREATED)
def upload_media_asset(
    request: Request,
    file: UploadFile = File(...),
    title: str = Form(min_length=2, max_length=200),
    media_type: str = Form(...),
    creator_name: str = Form(min_length=2, max_length=180),
    rights_holder: str = Form(min_length=2, max_length=180),
    license_code: str = Form(default="unknown"),
    origin_url: str | None = Form(default=None),
    license_url: str | None = Form(default=None),
    evidence_url: str | None = Form(default=None),
    permitted_uses: list[str] = Form(default=[]),
    publication_restrictions: str | None = Form(default=None, max_length=4000),
    required_attribution: str | None = Form(default=None, max_length=1000),
    article_slug: str | None = Form(default=None, max_length=160),
    version_number: int | None = Form(default=None, ge=1),
    usage_context: str = Form(default="web"),
    alt_text: str | None = Form(default=None, max_length=500),
    caption: str | None = Form(default=None, max_length=2000),
    display_order: int = Form(default=0, ge=0, le=10000),
    db: Session = Depends(get_db),
    user: User = Depends(require_permissions(MANAGE)),
) -> MediaAssetAdminResponse:
    enforce_rate_limit(request, f"media-upload:{user.id}", limit=5, window_seconds=60)
    if media_type not in {"image", "illustration", "infographic", "video", "audio", "document"}:
        raise HTTPException(status_code=422, detail="Unsupported media type for binary upload")
    if license_code not in ALLOWED_UPLOAD_LICENSES:
        raise HTTPException(status_code=422, detail="Unsupported media licence")
    if usage_context not in ALLOWED_MEDIA_USAGES or not permitted_uses:
        raise HTTPException(status_code=422, detail="At least one valid permitted use is required")
    if any(value not in ALLOWED_MEDIA_USAGES for value in permitted_uses):
        raise HTTPException(status_code=422, detail="One or more permitted uses are invalid")
    article_slug = article_slug.strip() if article_slug and article_slug.strip() else None
    if (article_slug is None) != (version_number is None):
        raise HTTPException(status_code=422, detail="article_slug and version_number must be supplied together")
    if media_type in {"image", "illustration", "infographic"} and article_slug and not (alt_text or "").strip():
        raise HTTPException(status_code=422, detail="Alternative text is required when attaching visual media to a story")
    article = _article_for_attachment(db, article_slug, version_number, usage_context, user) if article_slug and version_number else None

    safe_name = _safe_original_filename(file.filename)
    suffix = Path(safe_name).suffix.lower()
    if suffix not in IMAGE_EXTENSIONS | VIDEO_EXTENSIONS | AUDIO_EXTENSIONS | DOCUMENT_EXTENSIONS:
        raise HTTPException(status_code=415, detail="Only JPEG, PNG, WEBP, MP4, MP3, WAV and PDF uploads are supported")

    root = Path(settings.media_storage_root).expanduser().resolve()
    quarantine = root / "quarantine"
    objects = root / "objects"
    quarantine.mkdir(parents=True, exist_ok=True, mode=0o700)
    objects.mkdir(parents=True, exist_ok=True, mode=0o700)
    os.chmod(quarantine, 0o700)
    os.chmod(objects, 0o700)
    temporary = quarantine / (uuid.uuid4().hex + ".part")
    normalized = quarantine / (uuid.uuid4().hex + ".normalized")
    final_path: Path | None = None

    try:
        total = 0
        with temporary.open("xb") as target:
            os.chmod(temporary, 0o600)
            while True:
                chunk = file.file.read(64 * 1024)
                if not chunk:
                    break
                total += len(chunk)
                if total > settings.media_upload_max_bytes:
                    raise HTTPException(status_code=413, detail="Uploaded file exceeds the configured size limit")
                target.write(chunk)
        if total == 0:
            raise HTTPException(status_code=422, detail="Uploaded file is empty")

        with temporary.open("rb") as source:
            header = source.read(32)
        detected_group, detected_mime, extension = _detect_upload_signature(safe_name, header)
        if detected_group == "image" and media_type not in {"image", "illustration", "infographic"}:
            raise HTTPException(status_code=422, detail="Selected media type does not match the uploaded image")
        if detected_group != media_type and not (detected_group == "image" and media_type in {"illustration", "infographic"}):
            raise HTTPException(status_code=422, detail="Selected media type does not match the uploaded file")

        scan_path = temporary
        if detected_group == "document":
            _validate_pdf_container(temporary)
        if detected_group == "image":
            detected_mime, extension = _normalize_image(temporary, normalized)
            scan_path = normalized
            temporary.unlink(missing_ok=True)

        file_size = scan_path.stat().st_size
        if file_size > settings.media_upload_max_bytes:
            raise HTTPException(status_code=413, detail="Normalized file exceeds the configured size limit")
        scan_engine = _scan_with_clamd(scan_path)
        digest = _file_sha256(scan_path)
        storage_key = uuid.uuid4().hex + "." + extension
        final_path = objects / storage_key
        os.replace(scan_path, final_path)
        os.chmod(final_path, 0o600)

        asset_id = str(uuid.uuid4())
        now = utc_now()
        asset = MediaAsset(
            id=asset_id,
            title=title.strip(),
            media_type=media_type,
            storage_url=f"/api/media-assets/{asset_id}/content",
            upload_source="uploaded",
            storage_key=storage_key,
            original_filename=safe_name,
            detected_mime_type=detected_mime,
            sha256_digest=digest,
            file_size_bytes=file_size,
            scan_status="clean",
            scan_engine=scan_engine,
            scanned_at=now,
            creator_name=creator_name.strip(),
            rights_holder=rights_holder.strip(),
            license_code=license_code,
            origin_url=_https(origin_url, "origin_url"),
            license_url=_https(license_url, "license_url"),
            evidence_url=_https(evidence_url, "evidence_url"),
            permitted_uses=list(dict.fromkeys(permitted_uses)),
            publication_restrictions=publication_restrictions.strip() if publication_restrictions else None,
            required_attribution=required_attribution.strip() if required_attribution else None,
            rights_status="pending",
            is_active=True,
            created_by_user_id=user.id,
            updated_by_user_id=user.id,
            created_at=now,
            updated_at=now,
        )
        db.add(asset)
        db.flush()
        _event(db, asset, user, "created", to_status="pending", changed_fields=["uploaded_file", "sha256", "malware_scan"])
        if article is not None and version_number is not None:
            attachment = NewsMediaAttachment(
                asset_id=asset.id,
                article_id=article.id,
                version_number=version_number,
                usage_context=usage_context,
                alt_text=alt_text.strip() if alt_text else None,
                caption=caption.strip() if caption else None,
                display_order=display_order,
                attached_by_user_id=user.id,
            )
            db.add(attachment)
            _event(db, asset, user, "attached", note=f"{article.slug} version {version_number}")
        add_audit_event(
            db,
            action="media_asset.uploaded",
            resource_type="media_asset",
            resource_id=asset.id,
            actor_user_id=user.id,
            metadata={"media_type": media_type, "scan_status": "clean", "sha256": digest, "file_size_bytes": file_size},
            request_id=getattr(request.state, "request_id", None),
        )
        db.commit()
        db.refresh(asset)
        return _response(db, asset)
    except HTTPException:
        db.rollback()
        if final_path is not None:
            final_path.unlink(missing_ok=True)
        raise
    except Exception:
        db.rollback()
        if final_path is not None:
            final_path.unlink(missing_ok=True)
        raise HTTPException(status_code=500, detail="Media upload could not be completed safely")
    finally:
        temporary.unlink(missing_ok=True)
        normalized.unlink(missing_ok=True)


@router.get("/api/media-assets/{asset_id}/content")
def serve_published_media_asset(
    asset_id: str,
    db: Session = Depends(get_db),
):
    asset = db.get(MediaAsset, asset_id)
    if asset is None or asset.upload_source != "uploaded" or asset.scan_status != "clean" or not asset.storage_key:
        raise HTTPException(status_code=404, detail="Media asset not found")
    if not _allowed(asset, "web"):
        raise HTTPException(status_code=404, detail="Media asset not found")
    attached = db.scalar(
        select(NewsMediaAttachment.id)
        .join(NewsArticle, NewsArticle.id == NewsMediaAttachment.article_id)
        .where(
            NewsMediaAttachment.asset_id == asset.id,
            NewsMediaAttachment.usage_context == "web",
            NewsArticle.status == "published",
            NewsArticle.published_version_number == NewsMediaAttachment.version_number,
        )
        .limit(1)
    )
    if attached is None:
        raise HTTPException(status_code=404, detail="Media asset not found")
    if not re.fullmatch(r"[0-9a-f]{32}\.(?:webp|mp4|mp3|wav|pdf)", asset.storage_key):
        raise HTTPException(status_code=404, detail="Media asset not found")
    root = (Path(settings.media_storage_root).expanduser().resolve() / "objects").resolve()
    path = (root / asset.storage_key).resolve()
    if not path.is_relative_to(root) or not path.is_file():
        raise HTTPException(status_code=404, detail="Media asset not found")
    disposition = "attachment" if asset.detected_mime_type == "application/pdf" else "inline"
    return FileResponse(
        path,
        media_type=asset.detected_mime_type or "application/octet-stream",
        headers={
            "Content-Disposition": f'{disposition}; filename="{asset.id}.{Path(asset.storage_key).suffix.lstrip(".")}"',
            "X-Content-Type-Options": "nosniff",
            "Content-Security-Policy": "default-src 'none'; sandbox",
            "Cache-Control": "no-store",
        },
    )


def ensure_version_media_rights(db: Session, article: NewsArticle) -> None:
    rows=db.execute(select(NewsMediaAttachment,MediaAsset).join(MediaAsset,MediaAsset.id==NewsMediaAttachment.asset_id)
        .where(NewsMediaAttachment.article_id==article.id,NewsMediaAttachment.version_number==article.current_version_number)).all()
    for attachment,asset in rows:
        if not _allowed(asset,attachment.usage_context):
            raise HTTPException(status_code=409,detail=f"Publication blocked: media rights are not cleared for asset {asset.id}")


def public_media_for_version(db: Session,article_id: str,version_number: int) -> list[PublishedMediaAssetResponse]:
    rows=db.execute(select(MediaAsset,NewsMediaAttachment).join(NewsMediaAttachment,NewsMediaAttachment.asset_id==MediaAsset.id)
        .where(NewsMediaAttachment.article_id==article_id,NewsMediaAttachment.version_number==version_number,
            NewsMediaAttachment.usage_context=="web",MediaAsset.is_active.is_(True),MediaAsset.rights_status=="cleared")
        .order_by(NewsMediaAttachment.display_order,NewsMediaAttachment.created_at)).all()
    return [PublishedMediaAssetResponse(id=a.id,title=a.title,media_type=a.media_type,media_url=a.storage_url,
        alt_text=link.alt_text,caption=link.caption,creator_name=a.creator_name,rights_holder=a.rights_holder,
        license_code=a.license_code,attribution=a.required_attribution,usage_context=link.usage_context)
        for a,link in rows if _allowed(a,"web")]
