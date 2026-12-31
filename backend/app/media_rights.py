from datetime import datetime, timezone
from typing import Any
from urllib.parse import urlsplit

from fastapi import APIRouter, Depends, HTTPException, Query, Request, status
from sqlalchemy import and_, desc, func, select
from sqlalchemy.orm import Session

from app.audit_service import add_audit_event
from app.database import get_db
from app.dependencies import require_permissions
from app.models import MediaAsset, MediaRightsEvent, NewsArticle, NewsMediaAttachment, NewsVersion, User, utc_now
from app.rbac_service import active_permission_slugs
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
        origin_url=asset.origin_url,creator_name=asset.creator_name,rights_holder=asset.rights_holder,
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
