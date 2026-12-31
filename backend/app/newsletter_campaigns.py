from datetime import timezone

from fastapi import APIRouter, Depends, HTTPException, Request, status
from sqlalchemy import and_, desc, func, or_, select
from sqlalchemy.orm import Session

from app.audit_service import add_audit_event
from app.database import get_db
from app.dependencies import require_permissions
from app.models import NewsletterCampaign, NewsletterCampaignDelivery, NewsArticle, User, utc_now
from app.rate_limit import enforce_rate_limit
from app.schemas import (
    NewsletterCampaignCreateRequest,
    NewsletterCampaignDeliveryResponse,
    NewsletterCampaignResponse,
    NewsletterCampaignScheduleRequest,
    NewsletterCampaignUpdateRequest,
    NewsletterDeliveryResolveRequest,
)


router = APIRouter(prefix="/api/newsletter/campaigns", tags=["newsletter-campaigns"])
MANAGE_PERMISSION = "newsletter.manage"
PUBLIC_STATES = {
    "published", "correction_draft", "correction_submitted", "correction_approved",
    "correction_revision_required", "correction_rejected",
}


def _validate_article_slugs(db: Session, campaign_type: str, slugs: list[str]) -> list[str]:
    normalized = list(dict.fromkeys(slug.strip() for slug in slugs if slug.strip()))
    if campaign_type == "selected_stories" and not normalized:
        raise HTTPException(status_code=422, detail="A selected-stories campaign must include at least one published story")
    if len(normalized) > 20:
        raise HTTPException(status_code=422, detail="A campaign may include at most 20 stories")
    if normalized:
        rows = db.scalars(
            select(NewsArticle).where(
                NewsArticle.slug.in_(normalized),
                NewsArticle.status.in_(PUBLIC_STATES),
                NewsArticle.published_version_number.is_not(None),
                NewsArticle.published_at.is_not(None),
            )
        ).all()
        found = {row.slug for row in rows}
        if found != set(normalized):
            raise HTTPException(status_code=422, detail="Campaign story list contains a missing or non-public article")
    return normalized


def _response(db: Session, campaign: NewsletterCampaign) -> NewsletterCampaignResponse:
    sent_count = int(db.scalar(
        select(func.count(NewsletterCampaignDelivery.id)).where(
            NewsletterCampaignDelivery.campaign_id == campaign.id,
            NewsletterCampaignDelivery.status == "sent",
        )
    ) or 0)
    failed_count = int(db.scalar(
        select(func.count(NewsletterCampaignDelivery.id)).where(
            NewsletterCampaignDelivery.campaign_id == campaign.id,
            NewsletterCampaignDelivery.status == "failed",
            NewsletterCampaignDelivery.next_attempt_at.is_(None),
        )
    ) or 0)
    recipient_count = int(db.scalar(
        select(func.count(NewsletterCampaignDelivery.id)).where(
            NewsletterCampaignDelivery.campaign_id == campaign.id,
        )
    ) or 0)
    delivery_unknown_count = int(db.scalar(
        select(func.count(NewsletterCampaignDelivery.id)).where(
            NewsletterCampaignDelivery.campaign_id == campaign.id,
            NewsletterCampaignDelivery.status == "delivery_unknown",
        )
    ) or 0)
    return NewsletterCampaignResponse(
        id=campaign.id,
        name=campaign.name,
        subject=campaign.subject,
        introduction=campaign.introduction,
        campaign_type=campaign.campaign_type,
        cadence=campaign.cadence,
        article_slugs=campaign.article_slugs or [],
        status=campaign.status,
        scheduled_at=campaign.scheduled_at,
        next_run_at=campaign.next_run_at,
        last_sent_at=campaign.last_sent_at,
        recipient_count=recipient_count,
        sent_count=sent_count,
        failed_count=failed_count,
        delivery_unknown_count=delivery_unknown_count,
        created_at=campaign.created_at,
    )


@router.get("", response_model=list[NewsletterCampaignResponse])
def list_campaigns(
    request: Request,
    limit: int = 50,
    offset: int = 0,
    db: Session = Depends(get_db),
    user: User = Depends(require_permissions(MANAGE_PERMISSION)),
) -> list[NewsletterCampaignResponse]:
    enforce_rate_limit(request, f"newsletter-campaign:list:{user.id}", limit=60, window_seconds=60)
    campaigns = db.scalars(
        select(NewsletterCampaign)
        .order_by(desc(NewsletterCampaign.created_at), desc(NewsletterCampaign.id))
        .offset(offset)
        .limit(max(1, min(limit, 100)))
    ).all()
    return [_response(db, campaign) for campaign in campaigns]


@router.post("", response_model=NewsletterCampaignResponse, status_code=status.HTTP_201_CREATED)
def create_campaign(
    payload: NewsletterCampaignCreateRequest,
    request: Request,
    db: Session = Depends(get_db),
    user: User = Depends(require_permissions(MANAGE_PERMISSION)),
) -> NewsletterCampaignResponse:
    enforce_rate_limit(request, f"newsletter-campaign:create:{user.id}", limit=20, window_seconds=3600)
    slugs = _validate_article_slugs(db, payload.campaign_type, payload.article_slugs)
    now = utc_now()
    campaign = NewsletterCampaign(
        name=payload.name.strip(),
        subject=payload.subject.strip(),
        introduction=payload.introduction.strip(),
        campaign_type=payload.campaign_type,
        cadence=payload.cadence,
        article_slugs=slugs,
        status="draft",
        scheduled_at=None,
        next_run_at=None,
        last_enqueued_at=None,
        last_sent_at=None,
        created_by_user_id=user.id,
        updated_by_user_id=user.id,
        created_at=now,
        updated_at=now,
    )
    db.add(campaign)
    db.flush()
    add_audit_event(
        db,
        action="newsletter.campaign_created",
        resource_type="newsletter_campaign",
        resource_id=campaign.id,
        actor_user_id=user.id,
        metadata={"campaign_type": campaign.campaign_type, "cadence": campaign.cadence, "story_count": len(slugs)},
        request_id=getattr(request.state, "request_id", None),
    )
    db.commit()
    db.refresh(campaign)
    return _response(db, campaign)


@router.patch("/{campaign_id}", response_model=NewsletterCampaignResponse)
def update_campaign(
    campaign_id: str,
    payload: NewsletterCampaignUpdateRequest,
    request: Request,
    db: Session = Depends(get_db),
    user: User = Depends(require_permissions(MANAGE_PERMISSION)),
) -> NewsletterCampaignResponse:
    enforce_rate_limit(request, f"newsletter-campaign:update:{user.id}", limit=60, window_seconds=3600)
    campaign = db.get(NewsletterCampaign, campaign_id)
    if campaign is None:
        raise HTTPException(status_code=404, detail="Newsletter campaign not found")
    if campaign.status != "draft":
        raise HTTPException(status_code=409, detail="Only a draft campaign can be edited")
    changes = payload.model_dump(exclude_unset=True)
    if not changes:
        raise HTTPException(status_code=422, detail="At least one campaign field must be provided")
    if any(value is None for value in changes.values()):
        raise HTTPException(status_code=422, detail="Campaign fields cannot be set to null")
    campaign_type = changes.get("campaign_type", campaign.campaign_type)
    slugs = changes.get("article_slugs", campaign.article_slugs or [])
    if "campaign_type" in changes or "article_slugs" in changes:
        changes["article_slugs"] = _validate_article_slugs(db, campaign_type, slugs)
    for field, value in changes.items():
        setattr(campaign, field, value.strip() if isinstance(value, str) else value)
    campaign.updated_by_user_id = user.id
    campaign.updated_at = utc_now()
    add_audit_event(
        db,
        action="newsletter.campaign_updated",
        resource_type="newsletter_campaign",
        resource_id=campaign.id,
        actor_user_id=user.id,
        metadata={"changed_fields": sorted(changes)},
        request_id=getattr(request.state, "request_id", None),
    )
    db.commit()
    db.refresh(campaign)
    return _response(db, campaign)


@router.post("/{campaign_id}/schedule", response_model=NewsletterCampaignResponse)
def schedule_campaign(
    campaign_id: str,
    payload: NewsletterCampaignScheduleRequest,
    request: Request,
    db: Session = Depends(get_db),
    user: User = Depends(require_permissions(MANAGE_PERMISSION)),
) -> NewsletterCampaignResponse:
    enforce_rate_limit(request, f"newsletter-campaign:schedule:{user.id}", limit=30, window_seconds=3600)
    campaign = db.get(NewsletterCampaign, campaign_id)
    if campaign is None:
        raise HTTPException(status_code=404, detail="Newsletter campaign not found")
    if campaign.status not in {"draft", "failed"}:
        raise HTTPException(status_code=409, detail="Only a draft or failed campaign can be scheduled")
    if payload.scheduled_at.tzinfo is None or payload.scheduled_at.utcoffset() is None:
        raise HTTPException(status_code=422, detail="Campaign schedule must include a timezone")
    scheduled_at = payload.scheduled_at.astimezone(timezone.utc)
    if scheduled_at <= utc_now():
        raise HTTPException(status_code=422, detail="Campaign schedule must be in the future")
    campaign.status = "scheduled"
    campaign.scheduled_at = scheduled_at
    campaign.next_run_at = scheduled_at
    campaign.last_enqueued_at = None
    campaign.last_sent_at = None
    campaign.updated_by_user_id = user.id
    campaign.updated_at = utc_now()
    add_audit_event(
        db,
        action="newsletter.campaign_scheduled",
        resource_type="newsletter_campaign",
        resource_id=campaign.id,
        actor_user_id=user.id,
        metadata={"scheduled_at": scheduled_at.isoformat(), "cadence": campaign.cadence},
        request_id=getattr(request.state, "request_id", None),
    )
    db.commit()
    db.refresh(campaign)
    return _response(db, campaign)


def _delivery_response(delivery: NewsletterCampaignDelivery) -> NewsletterCampaignDeliveryResponse:
    return NewsletterCampaignDeliveryResponse(
        id=delivery.id,
        subscription_id=delivery.subscription_id,
        period_key=delivery.period_key,
        status=delivery.status,
        attempt_count=delivery.attempt_count,
        next_attempt_at=delivery.next_attempt_at,
        lease_until=delivery.lease_until,
        sent_at=delivery.sent_at,
        last_error_code=delivery.last_error_code,
        updated_at=delivery.updated_at,
    )


@router.get("/{campaign_id}/deliveries", response_model=list[NewsletterCampaignDeliveryResponse])
def list_campaign_deliveries(
    campaign_id: str,
    request: Request,
    limit: int = 100,
    offset: int = 0,
    db: Session = Depends(get_db),
    user: User = Depends(require_permissions(MANAGE_PERMISSION)),
) -> list[NewsletterCampaignDeliveryResponse]:
    enforce_rate_limit(request, f"newsletter-campaign:deliveries:{user.id}", limit=60, window_seconds=60)
    if db.get(NewsletterCampaign, campaign_id) is None:
        raise HTTPException(status_code=404, detail="Newsletter campaign not found")
    rows = db.scalars(
        select(NewsletterCampaignDelivery)
        .where(NewsletterCampaignDelivery.campaign_id == campaign_id)
        .order_by(desc(NewsletterCampaignDelivery.updated_at), desc(NewsletterCampaignDelivery.id))
        .offset(max(0, offset))
        .limit(max(1, min(limit, 200)))
    ).all()
    return [_delivery_response(row) for row in rows]


@router.post(
    "/{campaign_id}/deliveries/{delivery_id}/resolve",
    response_model=NewsletterCampaignDeliveryResponse,
)
def resolve_uncertain_delivery(
    campaign_id: str,
    delivery_id: str,
    payload: NewsletterDeliveryResolveRequest,
    request: Request,
    db: Session = Depends(get_db),
    user: User = Depends(require_permissions(MANAGE_PERMISSION)),
) -> NewsletterCampaignDeliveryResponse:
    enforce_rate_limit(request, f"newsletter-campaign:resolve:{user.id}", limit=20, window_seconds=3600)
    campaign = db.scalar(
        select(NewsletterCampaign)
        .where(NewsletterCampaign.id == campaign_id)
        .with_for_update()
    )
    if campaign is None:
        raise HTTPException(status_code=404, detail="Newsletter campaign not found")
    delivery = db.scalar(
        select(NewsletterCampaignDelivery)
        .where(
            NewsletterCampaignDelivery.id == delivery_id,
            NewsletterCampaignDelivery.campaign_id == campaign_id,
        )
        .with_for_update()
    )
    if delivery is None:
        raise HTTPException(status_code=404, detail="Campaign delivery not found")
    if delivery.status != "delivery_unknown":
        raise HTTPException(status_code=409, detail="Only deliveries with an unknown SMTP outcome can be resolved")

    now = utc_now()
    if payload.decision == "mark_sent":
        delivery.status = "sent"
        delivery.sent_at = now
        delivery.next_attempt_at = None
        delivery.last_error_code = None
        campaign.last_sent_at = now
    else:
        # This decision is deliberately explicit: the manager confirms that
        # the recipient did not receive the message before allowing a retry.
        delivery.status = "pending"
        delivery.sent_at = None
        delivery.next_attempt_at = now
        delivery.last_error_code = "admin_confirmed_not_sent"

    delivery.lease_until = None
    delivery.updated_at = now
    # The session factory disables autoflush; campaign aggregate queries must
    # see this delivery's new state before deciding whether the campaign is held.
    db.flush()
    if campaign.cadence == "once":
        pending_or_retryable = int(db.scalar(
            select(func.count(NewsletterCampaignDelivery.id)).where(
                NewsletterCampaignDelivery.campaign_id == campaign.id,
                or_(
                    NewsletterCampaignDelivery.status.in_(("pending", "sending")),
                    and_(
                        NewsletterCampaignDelivery.status == "failed",
                        NewsletterCampaignDelivery.next_attempt_at.is_not(None),
                    ),
                ),
            )
        ) or 0)
        unknown = int(db.scalar(
            select(func.count(NewsletterCampaignDelivery.id)).where(
                NewsletterCampaignDelivery.campaign_id == campaign.id,
                NewsletterCampaignDelivery.status == "delivery_unknown",
            )
        ) or 0)
        terminal_failed = int(db.scalar(
            select(func.count(NewsletterCampaignDelivery.id)).where(
                NewsletterCampaignDelivery.campaign_id == campaign.id,
                NewsletterCampaignDelivery.status == "failed",
                NewsletterCampaignDelivery.next_attempt_at.is_(None),
            )
        ) or 0)
        if unknown:
            # Hold all pending retries until every ambiguous delivery in this
            # one-off campaign has an explicit manager decision.
            campaign.status = "needs_review"
        elif pending_or_retryable:
            campaign.status = "sending"
        else:
            campaign.status = "failed" if terminal_failed else "sent"
            campaign.last_sent_at = campaign.last_sent_at or now
        campaign.updated_at = now

    add_audit_event(
        db,
        action="newsletter.delivery_outcome_resolved",
        resource_type="newsletter_campaign_delivery",
        resource_id=delivery.id,
        actor_user_id=user.id,
        outcome="success",
        metadata={
            "campaign_id": campaign.id,
            "decision": payload.decision,
            "reason": payload.reason.strip(),
            "attempt_count": delivery.attempt_count,
            "resulting_status": delivery.status,
        },
        request_id=getattr(request.state, "request_id", None),
    )
    db.commit()
    db.refresh(delivery)
    return _delivery_response(delivery)


@router.post("/{campaign_id}/cancel", response_model=NewsletterCampaignResponse)
def cancel_campaign(
    campaign_id: str,
    request: Request,
    db: Session = Depends(get_db),
    user: User = Depends(require_permissions(MANAGE_PERMISSION)),
) -> NewsletterCampaignResponse:
    enforce_rate_limit(request, f"newsletter-campaign:cancel:{user.id}", limit=30, window_seconds=3600)
    campaign = db.get(NewsletterCampaign, campaign_id)
    if campaign is None:
        raise HTTPException(status_code=404, detail="Newsletter campaign not found")
    if campaign.status not in {"draft", "scheduled"}:
        raise HTTPException(status_code=409, detail="A campaign that has started sending cannot be cancelled from this endpoint")
    campaign.status = "cancelled"
    campaign.next_run_at = None
    campaign.updated_by_user_id = user.id
    campaign.updated_at = utc_now()
    add_audit_event(
        db,
        action="newsletter.campaign_cancelled",
        resource_type="newsletter_campaign",
        resource_id=campaign.id,
        actor_user_id=user.id,
        request_id=getattr(request.state, "request_id", None),
    )
    db.commit()
    db.refresh(campaign)
    return _response(db, campaign)
