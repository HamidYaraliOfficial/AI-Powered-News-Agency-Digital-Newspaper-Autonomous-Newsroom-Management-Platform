import hashlib
import secrets
from typing import Literal

from cryptography.fernet import Fernet, InvalidToken

from fastapi import APIRouter, Depends, HTTPException, Query, Request, status
from sqlalchemy import desc, func, select
from sqlalchemy.orm import Session

from app.audit_service import add_audit_event
from app.config import settings
from app.database import get_db
from app.dependencies import require_permissions
from app.models import NewsArticle, ReaderFeedback, ReaderFeedbackEvent, User, utc_now
from app.notification_service import add_user_notification
from app.rate_limit import enforce_rate_limit
from app.rbac_service import active_permission_slugs
from app.schemas import (
    ReaderFeedbackAdminEvent,
    ReaderFeedbackAdminResponse,
    ReaderFeedbackCreateRequest,
    ReaderFeedbackCreatedResponse,
    ReaderFeedbackListResponse,
    ReaderFeedbackPublicEvent,
    ReaderFeedbackStaffCandidate,
    ReaderFeedbackStatusResponse,
    ReaderFeedbackTrackRequest,
    ReaderFeedbackUpdateRequest,
)


router = APIRouter(prefix="/api/reader-feedback", tags=["reader-feedback"])
MANAGE_PERMISSION = "feedback.manage"
PUBLIC_ARTICLE_STATES = (
    "published", "correction_draft", "correction_submitted", "correction_approved",
    "correction_revision_required", "correction_rejected",
)
STATUS_TRANSITIONS = {
    "received": {"triaged", "rejected"},
    "triaged": {"in_review", "resolved", "rejected"},
    "in_review": {"triaged", "resolved", "rejected"},
    "resolved": {"in_review"},
    "rejected": {"triaged"},
}
STATUS_LABELS_FA = {
    "received": "ثبت‌شده",
    "triaged": "دسته‌بندی اولیه",
    "in_review": "در حال بررسی",
    "resolved": "مختومه با نتیجه",
    "rejected": "پذیرفته‌نشده",
}



def _cipher() -> Fernet:
    key = settings.feedback_pii_encryption_key
    if not key:
        raise HTTPException(status_code=503, detail="Reader-feedback privacy encryption is unavailable")
    try:
        return Fernet(key.encode("utf-8"))
    except (ValueError, TypeError) as exc:
        raise HTTPException(status_code=503, detail="Reader-feedback privacy encryption is unavailable") from exc


def _encrypt_private(value: str | None) -> str | None:
    if value is None:
        return None
    return _cipher().encrypt(value.encode("utf-8")).decode("ascii")


def _decrypt_private(value: str | None) -> str | None:
    if value is None:
        return None
    try:
        return _cipher().decrypt(value.encode("ascii")).decode("utf-8")
    except (InvalidToken, UnicodeDecodeError, ValueError) as exc:
        raise HTTPException(status_code=503, detail="Reader-feedback data cannot be decrypted with the configured key") from exc


def _tracking_digest(code: str) -> str:
    return hashlib.sha256(code.encode("utf-8")).hexdigest()


def _load_public_article(db: Session, slug: str | None) -> NewsArticle | None:
    if slug is None:
        return None
    article = db.scalar(
        select(NewsArticle).where(
            NewsArticle.slug == slug,
            NewsArticle.status.in_(PUBLIC_ARTICLE_STATES),
            NewsArticle.published_version_number.is_not(None),
            NewsArticle.published_at.is_not(None),
        )
    )
    if article is None:
        raise HTTPException(status_code=422, detail="The referenced article is not publicly available")
    return article


def _article_slug(db: Session, article_id: str | None) -> str | None:
    if article_id is None:
        return None
    article = db.get(NewsArticle, article_id)
    return article.slug if article else None


def _public_status_response(db: Session, item: ReaderFeedback) -> ReaderFeedbackStatusResponse:
    events = db.scalars(
        select(ReaderFeedbackEvent)
        .where(
            ReaderFeedbackEvent.feedback_id == item.id,
            ReaderFeedbackEvent.public_message.is_not(None),
        )
        .order_by(ReaderFeedbackEvent.created_at, ReaderFeedbackEvent.id)
        .limit(100)
    ).all()
    return ReaderFeedbackStatusResponse(
        feedback_type=item.feedback_type,
        article_slug=_article_slug(db, item.article_id),
        status=item.status,
        received_at=item.created_at,
        updated_at=item.updated_at,
        public_resolution=item.public_resolution,
        history=[
            ReaderFeedbackPublicEvent(
                status=event.to_status or item.status,
                message=event.public_message or "",
                created_at=event.created_at,
            )
            for event in events
        ],
    )


def _admin_response(db: Session, item: ReaderFeedback) -> ReaderFeedbackAdminResponse:
    article = db.get(NewsArticle, item.article_id) if item.article_id else None
    assignee = db.get(User, item.assigned_to_user_id) if item.assigned_to_user_id else None
    events = db.scalars(
        select(ReaderFeedbackEvent)
        .where(ReaderFeedbackEvent.feedback_id == item.id)
        .order_by(ReaderFeedbackEvent.created_at, ReaderFeedbackEvent.id)
        .limit(200)
    ).all()
    return ReaderFeedbackAdminResponse(
        id=item.id,
        feedback_type=item.feedback_type,
        article_id=item.article_id,
        article_slug=article.slug if article else None,
        title=_decrypt_private(item.title_ciphertext) or "",
        message=_decrypt_private(item.message_ciphertext) or "",
        contact_email=_decrypt_private(item.contact_email_ciphertext),
        status=item.status,
        assigned_to_user_id=item.assigned_to_user_id,
        assigned_to_email=assignee.email if assignee else None,
        public_resolution=item.public_resolution,
        created_at=item.created_at,
        updated_at=item.updated_at,
        resolved_at=item.resolved_at,
        history=[
            ReaderFeedbackAdminEvent(
                id=event.id,
                actor_user_id=event.actor_user_id,
                event_type=event.event_type,
                from_status=event.from_status,
                to_status=event.to_status,
                public_message=event.public_message,
                internal_note=_decrypt_private(event.internal_note_ciphertext),
                created_at=event.created_at,
            )
            for event in events
        ],
    )


@router.post("", response_model=ReaderFeedbackCreatedResponse, status_code=status.HTTP_201_CREATED)
def submit_reader_feedback(
    payload: ReaderFeedbackCreateRequest,
    request: Request,
    db: Session = Depends(get_db),
) -> ReaderFeedbackCreatedResponse:
    enforce_rate_limit(
        request, "reader-feedback:submit",
        limit=5 if settings.app_env == "production" else 1000,
        window_seconds=3600,
    )
    if payload.contact_email and not payload.contact_consent:
        raise HTTPException(status_code=422, detail="Contact consent is required when an email address is supplied")
    if payload.contact_consent and not payload.contact_email:
        raise HTTPException(status_code=422, detail="An email address is required when contact consent is selected")
    if len(payload.title.strip()) < 5 or len(payload.message.strip()) < 30:
        raise HTTPException(status_code=422, detail="A non-empty title and a meaningful description are required")
    article = _load_public_article(db, payload.article_slug)
    _cipher()  # Fail closed before persisting any private content.
    tracking_code = "DF-" + secrets.token_urlsafe(32)
    now = utc_now()
    item = ReaderFeedback(
        tracking_digest=_tracking_digest(tracking_code),
        feedback_type=payload.feedback_type,
        article_id=article.id if article else None,
        title_ciphertext=_encrypt_private(payload.title.strip()) or "",
        message_ciphertext=_encrypt_private(payload.message.strip()) or "",
        contact_email_ciphertext=_encrypt_private(str(payload.contact_email).strip().lower()) if payload.contact_email else None,
        status="received",
        created_at=now,
        updated_at=now,
    )
    db.add(item)
    db.flush()
    db.add(
        ReaderFeedbackEvent(
            feedback_id=item.id,
            actor_user_id=None,
            event_type="received",
            from_status=None,
            to_status="received",
            public_message="درخواست شما با موفقیت ثبت شد و برای بررسی به تحریریه ارسال شد.",
            internal_note_ciphertext=None,
            created_at=now,
        )
    )
    add_audit_event(
        db,
        action="reader_feedback.submitted",
        resource_type="reader_feedback",
        resource_id=item.id,
        actor_type="anonymous",
        metadata={"feedback_type": item.feedback_type, "article_id": item.article_id, "contact_provided": bool(payload.contact_email)},
        request_id=getattr(request.state, "request_id", None),
    )
    db.commit()
    return ReaderFeedbackCreatedResponse(
        tracking_code=tracking_code,
        status="received",
        received_at=now,
        message="درخواست شما ثبت شد. کد رهگیری را در جای امن نگه دارید؛ این کد فقط یک‌بار نمایش داده می‌شود.",
    )


@router.post("/track", response_model=ReaderFeedbackStatusResponse)
def track_reader_feedback(
    payload: ReaderFeedbackTrackRequest,
    request: Request,
    db: Session = Depends(get_db),
) -> ReaderFeedbackStatusResponse:
    enforce_rate_limit(
        request, "reader-feedback:track",
        limit=10 if settings.app_env == "production" else 1000,
        window_seconds=900,
    )
    item = db.scalar(
        select(ReaderFeedback).where(
            ReaderFeedback.tracking_digest == _tracking_digest(payload.tracking_code)
        )
    )
    if item is None:
        raise HTTPException(status_code=404, detail="Feedback tracking code was not found")
    return _public_status_response(db, item)


@router.get("", response_model=ReaderFeedbackListResponse)
def list_reader_feedback(
    feedback_status: str | None = Query(default=None, alias="status"),
    feedback_type: Literal["correction", "complaint"] | None = None,
    limit: int = Query(default=50, ge=1, le=100),
    offset: int = Query(default=0, ge=0),
    db: Session = Depends(get_db),
    user: User = Depends(require_permissions(MANAGE_PERMISSION)),
) -> ReaderFeedbackListResponse:
    statement = select(ReaderFeedback)
    count_statement = select(func.count(ReaderFeedback.id))
    if feedback_status is not None:
        if feedback_status not in STATUS_TRANSITIONS:
            raise HTTPException(status_code=422, detail="Invalid feedback status")
        statement = statement.where(ReaderFeedback.status == feedback_status)
        count_statement = count_statement.where(ReaderFeedback.status == feedback_status)
    if feedback_type is not None:
        statement = statement.where(ReaderFeedback.feedback_type == feedback_type)
        count_statement = count_statement.where(ReaderFeedback.feedback_type == feedback_type)
    total = int(db.scalar(count_statement) or 0)
    rows = db.scalars(
        statement.order_by(desc(ReaderFeedback.created_at), desc(ReaderFeedback.id))
        .offset(offset).limit(limit)
    ).all()
    return ReaderFeedbackListResponse(items=[_admin_response(db, row) for row in rows], total=total, limit=limit, offset=offset)


@router.get("/staff", response_model=list[ReaderFeedbackStaffCandidate])
def list_feedback_staff(
    query: str = Query(default="", max_length=160),
    limit: int = Query(default=30, ge=1, le=100),
    db: Session = Depends(get_db),
    user: User = Depends(require_permissions(MANAGE_PERMISSION)),
) -> list[ReaderFeedbackStaffCandidate]:
    statement = select(User).where(User.is_active.is_(True)).order_by(User.email)
    if query.strip():
        statement = statement.where(User.email.ilike("%" + query.strip() + "%"))
    candidates = db.scalars(statement.limit(limit)).all()
    return [
        ReaderFeedbackStaffCandidate(id=candidate.id, email=candidate.email)
        for candidate in candidates
        if MANAGE_PERMISSION in active_permission_slugs(db, candidate)
    ]


@router.patch("/{feedback_id}", response_model=ReaderFeedbackAdminResponse)
def update_reader_feedback(
    feedback_id: str,
    payload: ReaderFeedbackUpdateRequest,
    request: Request,
    db: Session = Depends(get_db),
    user: User = Depends(require_permissions(MANAGE_PERMISSION)),
) -> ReaderFeedbackAdminResponse:
    item = db.scalar(select(ReaderFeedback).where(ReaderFeedback.id == feedback_id).with_for_update())
    if item is None:
        raise HTTPException(status_code=404, detail="Reader feedback was not found")
    now = utc_now()
    previous_status = item.status
    next_status = payload.status or previous_status
    if next_status != previous_status and next_status not in STATUS_TRANSITIONS[previous_status]:
        raise HTTPException(status_code=409, detail="This feedback status transition is not allowed")

    owner_changed = False
    if "assigned_to_user_id" in payload.model_fields_set:
        if payload.assigned_to_user_id is None:
            owner_changed = item.assigned_to_user_id is not None
            item.assigned_to_user_id = None
        else:
            assignee = db.get(User, payload.assigned_to_user_id)
            if assignee is None or not assignee.is_active or MANAGE_PERMISSION not in active_permission_slugs(db, assignee):
                raise HTTPException(status_code=422, detail="The selected owner is not an active feedback manager")
            owner_changed = item.assigned_to_user_id != assignee.id
            item.assigned_to_user_id = assignee.id

    if next_status == "resolved" and previous_status != "resolved":
        resolution = payload.public_resolution.strip() if payload.public_resolution else ""
        if not resolution:
            raise HTTPException(status_code=422, detail="A public resolution message is required to resolve feedback")
        item.public_resolution = resolution
        item.resolved_at = now
    elif "public_resolution" in payload.model_fields_set:
        item.public_resolution = payload.public_resolution.strip() if payload.public_resolution else None

    item.status = next_status
    item.updated_at = now
    status_changed = next_status != previous_status
    resolution_changed = "public_resolution" in payload.model_fields_set
    public_text = payload.public_message.strip() if payload.public_message and payload.public_message.strip() else None
    if public_text is None and status_changed:
        public_text = "وضعیت درخواست به «" + STATUS_LABELS_FA[next_status] + "» تغییر یافت."
    if public_text is None and resolution_changed and item.public_resolution:
        public_text = item.public_resolution
    has_notes = (
        bool(public_text)
        or bool(payload.internal_note and payload.internal_note.strip())
        or resolution_changed
    )
    if status_changed or owner_changed or has_notes:
        event_type = "status_changed" if status_changed else "assigned" if owner_changed else "updated"
        db.add(
            ReaderFeedbackEvent(
                feedback_id=item.id,
                actor_user_id=user.id,
                event_type=event_type,
                from_status=previous_status if status_changed else None,
                to_status=next_status if status_changed else None,
                public_message=public_text,
                internal_note_ciphertext=_encrypt_private(payload.internal_note.strip()) if payload.internal_note and payload.internal_note.strip() else None,
                created_at=now,
            )
        )
    if owner_changed and item.assigned_to_user_id:
        add_user_notification(
            db,
            recipient_user_id=item.assigned_to_user_id,
            actor_user_id=user.id,
            notification_type="feedback_assigned",
            title="پروندهٔ بازخورد جدید به شما ارجاع شد",
            message="یک پروندهٔ اصلاحیه یا شکایت برای بررسی به شما واگذار شد.",
            resource_type="reader_feedback",
            resource_id=item.id,
            action_url="/admin/feedback",
        )
    add_audit_event(
        db,
        action="reader_feedback.updated",
        resource_type="reader_feedback",
        resource_id=item.id,
        actor_user_id=user.id,
        metadata={
            "previous_status": previous_status,
            "status": item.status,
            "assigned_to_user_id": item.assigned_to_user_id,
            "public_resolution_changed": "public_resolution" in payload.model_fields_set,
        },
        request_id=getattr(request.state, "request_id", None),
    )
    db.commit()
    db.refresh(item)
    return _admin_response(db, item)
