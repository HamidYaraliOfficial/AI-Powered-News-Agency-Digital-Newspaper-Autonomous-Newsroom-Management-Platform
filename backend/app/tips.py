import hashlib
import secrets

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy import desc, select
from sqlalchemy.orm import Session

from app.database import get_db
from app.dependencies import require_roles
from app.models import NewsTip, User, utc_now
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
    db: Session = Depends(get_db),
) -> NewsTipCreatedResponse:
    if not payload.consent:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="Consent to the submission and privacy terms is required",
        )

    tracking_code = secrets.token_urlsafe(32)
    tip = NewsTip(
        tracking_digest=_tracking_digest(tracking_code),
        reporter_name=payload.reporter_name,
        contact_email=str(payload.contact_email).lower() if payload.contact_email else None,
        title=payload.title,
        description=payload.description,
        category=payload.category,
        event_location=payload.event_location,
        occurred_at=payload.occurred_at,
        confidentiality=payload.confidentiality,
        consent_at=utc_now(),
        status="received",
    )
    db.add(tip)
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
    db: Session = Depends(get_db),
) -> NewsTipStatusResponse:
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
    return [
        NewsTipQueueItemResponse(
            id=tip.id,
            title=tip.title,
            category=tip.category,
            event_location=tip.event_location,
            confidentiality=tip.confidentiality,
            status=tip.status,
            created_at=tip.created_at,
        )
        for tip in tips
    ]


@router.get("/{tip_id}/details", response_model=NewsTipPrivateDetailResponse)
def get_private_tip_details(
    tip_id: str,
    db: Session = Depends(get_db),
    user: User = Depends(require_roles("super_admin")),
) -> NewsTipPrivateDetailResponse:
    tip = db.get(NewsTip, tip_id)
    if tip is None:
        raise HTTPException(status_code=404, detail="Tip not found")

    return NewsTipPrivateDetailResponse(
        id=tip.id,
        reporter_name=tip.reporter_name,
        contact_email=tip.contact_email,
        title=tip.title,
        description=tip.description,
        category=tip.category,
        event_location=tip.event_location,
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
    db: Session = Depends(get_db),
    user: User = Depends(require_roles(*EDITOR_ROLES)),
) -> NewsTipStatusResponse:
    tip = db.get(NewsTip, tip_id)
    if tip is None:
        raise HTTPException(status_code=404, detail="Tip not found")

    tip.status = payload.status
    tip.public_note = payload.public_note
    if payload.internal_note is not None:
        tip.internal_note = payload.internal_note
    tip.updated_at = utc_now()
    db.commit()
    db.refresh(tip)

    return NewsTipStatusResponse(
        status=tip.status,
        public_note=tip.public_note,
        created_at=tip.created_at,
        updated_at=tip.updated_at,
    )
