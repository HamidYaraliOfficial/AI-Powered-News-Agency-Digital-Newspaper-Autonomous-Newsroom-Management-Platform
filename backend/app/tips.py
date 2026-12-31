import hashlib
import secrets

from fastapi import APIRouter, Depends, HTTPException, Query, Request, status
from sqlalchemy import desc, select
from sqlalchemy.orm import Session

from app.database import get_db
from app.audit_service import add_audit_event
from app.dependencies import require_roles
from app.models import NewsTip, User, utc_now
from app.privacy import decrypt_private, encrypt_private
from app.rate_limit import enforce_rate_limit
from app.schemas import (
    NewsTipCreate,
    NewsTipCreatedResponse,
    NewsTipPrivateDetailResponse,
    NewsTipQueueItemResponse,
    NewsTipStatusResponse,
    NewsTipStatusUpdate,
)


router = APIRouter(prefix="/api/tips", tags=["news tips"])

EDITOR_ROLES = ("section_editor", "editor_in_chief", "super_admin")
TIP_STATUSES = {
    "received",
    "initial_review",
    "assigned",
    "under_investigation",
    "more_information_required",
    "accepted",
    "rejected",
    "closed",
}


def _tracking_digest(tracking_code: str) -> str:
    return hashlib.sha256(tracking_code.encode("utf-8")).hexdigest()


@router.post("", response_model=NewsTipCreatedResponse, status_code=status.HTTP_201_CREATED)
def submit_news_tip(
    payload: NewsTipCreate,
    request: Request,
    db: Session = Depends(get_db),
) -> NewsTipCreatedResponse:
    enforce_rate_limit(request, "tips:create", limit=10, window_seconds=3600)
    if not payload.consent:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="Consent to the submission and privacy terms is required",
        )

    try:
        encrypted_reporter_name = encrypt_private(payload.reporter_name)
        encrypted_contact_email = encrypt_private(
            str(payload.contact_email).lower() if payload.contact_email else None
        )
        encrypted_title = encrypt_private(payload.title)
        encrypted_description = encrypt_private(payload.description)
        encrypted_location = encrypt_private(payload.event_location)
    except RuntimeError:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Private submission storage is not configured",
        )

    tracking_code = secrets.token_urlsafe(32)
    tip = NewsTip(
        tracking_digest=_tracking_digest(tracking_code),
        reporter_name_ciphertext=encrypted_reporter_name,
        contact_email_ciphertext=encrypted_contact_email,
        title_ciphertext=encrypted_title,
        description_ciphertext=encrypted_description,
        category=payload.category,
        event_location_ciphertext=encrypted_location,
        occurred_at=payload.occurred_at,
        confidentiality=payload.confidentiality,
        consent_at=utc_now(),
        status="received",
    )
    db.add(tip)
    db.flush()
    add_audit_event(
        db,
        action="tip.submitted",
        resource_type="news_tip",
        resource_id=tip.id,
        actor_type="anonymous",
        metadata={"confidentiality": tip.confidentiality},
        request_id=getattr(request.state, "request_id", None),
    )
    db.commit()
    db.refresh(tip)
    return NewsTipCreatedResponse(
        tracking_code=tracking_code,
        status=tip.status,
        created_at=tip.created_at,
    )


@router.get("/status/{tracking_code}", response_model=NewsTipStatusResponse)
def get_tip_status(
    tracking_code: str,
    request: Request,
    db: Session = Depends(get_db),
) -> NewsTipStatusResponse:
    enforce_rate_limit(request, "tips:status", limit=30, window_seconds=60)
    if not 32 <= len(tracking_code) <= 128:
        raise HTTPException(status_code=404, detail="Tracking record not found")

    tip = db.scalar(
        select(NewsTip).where(NewsTip.tracking_digest == _tracking_digest(tracking_code))
    )
    if tip is None:
        raise HTTPException(status_code=404, detail="Tracking record not found")

    return NewsTipStatusResponse(
        status=tip.status,
        public_note=tip.public_note,
        created_at=tip.created_at,
        updated_at=tip.updated_at,
    )


@router.get("/inbox", response_model=list[NewsTipQueueItemResponse])
def list_tip_inbox(
    tip_status: str | None = Query(default=None, alias="status"),
    limit: int = Query(default=50, ge=1, le=100),
    db: Session = Depends(get_db),
    user: User = Depends(require_roles(*EDITOR_ROLES)),
) -> list[NewsTipQueueItemResponse]:
    statement = select(NewsTip).order_by(desc(NewsTip.created_at)).limit(limit)
    if tip_status is not None:
        if tip_status not in TIP_STATUSES:
            raise HTTPException(status_code=422, detail="Unknown tip status")
        statement = statement.where(NewsTip.status == tip_status)

    tips = db.scalars(statement).all()
    queue_items = []
    for tip in tips:
        # Keep confidential subject details out of the general editorial queue.
        title = None if tip.confidentiality else decrypt_private(tip.title_ciphertext)
        location = None if tip.confidentiality else decrypt_private(tip.event_location_ciphertext)
        queue_items.append(
            NewsTipQueueItemResponse(
                id=tip.id,
                title=title,
                category=tip.category,
                event_location=location,
                confidentiality=tip.confidentiality,
                status=tip.status,
                created_at=tip.created_at,
            )
        )
    return queue_items


@router.get("/{tip_id}/details", response_model=NewsTipPrivateDetailResponse)
def get_private_tip_details(
    tip_id: str,
    db: Session = Depends(get_db),
    user: User = Depends(require_roles("super_admin")),
) -> NewsTipPrivateDetailResponse:
    tip = db.get(NewsTip, tip_id)
    if tip is None:
        raise HTTPException(status_code=404, detail="Tip not found")

    try:
        reporter_name = decrypt_private(tip.reporter_name_ciphertext)
        contact_email = decrypt_private(tip.contact_email_ciphertext)
        title = decrypt_private(tip.title_ciphertext)
        description = decrypt_private(tip.description_ciphertext)
        event_location = decrypt_private(tip.event_location_ciphertext)
    except RuntimeError:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Private tip data is unavailable; verify the encryption key configuration",
        )

    return NewsTipPrivateDetailResponse(
        id=tip.id,
        reporter_name=reporter_name,
        contact_email=contact_email,
        title=title,
        description=description,
        category=tip.category,
        event_location=event_location,
        occurred_at=tip.occurred_at,
        confidentiality=tip.confidentiality,
        status=tip.status,
        public_note=tip.public_note,
        internal_note=tip.internal_note,
        created_at=tip.created_at,
        updated_at=tip.updated_at,
    )


@router.patch("/{tip_id}/status", response_model=NewsTipStatusResponse)
def update_tip_status(
    tip_id: str,
    payload: NewsTipStatusUpdate,
    request: Request,
    db: Session = Depends(get_db),
    user: User = Depends(require_roles(*EDITOR_ROLES)),
) -> NewsTipStatusResponse:
    tip = db.get(NewsTip, tip_id)
    if tip is None:
        raise HTTPException(status_code=404, detail="Tip not found")

    previous_status = tip.status
    tip.status = payload.status
    tip.public_note = payload.public_note
    if payload.internal_note is not None:
        tip.internal_note = payload.internal_note
    tip.updated_at = utc_now()
    add_audit_event(
        db,
        action="tip.status_updated",
        resource_type="news_tip",
        resource_id=tip.id,
        actor_user_id=user.id,
        metadata={"previous_status": previous_status, "new_status": tip.status},
        request_id=getattr(request.state, "request_id", None),
    )
    db.commit()
    db.refresh(tip)

    return NewsTipStatusResponse(
        status=tip.status,
        public_note=tip.public_note,
        created_at=tip.created_at,
        updated_at=tip.updated_at,
    )
