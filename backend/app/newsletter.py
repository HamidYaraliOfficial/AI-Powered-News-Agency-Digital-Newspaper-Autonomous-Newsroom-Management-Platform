import hashlib
import hmac
import secrets
from datetime import timedelta

from cryptography.fernet import Fernet, InvalidToken

from fastapi import APIRouter, Depends, HTTPException, Request, status
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.audit_service import add_audit_event
from app.config import settings
from app.database import get_db
from app.email_service import EmailDeliveryError, send_email
from app.models import NewsletterSubscription, utc_now
from app.rate_limit import enforce_rate_limit
from app.schemas import (
    NewsletterMessageResponse,
    NewsletterSubscribeRequest,
    NewsletterTokenRequest,
)


router = APIRouter(prefix="/api/newsletter", tags=["newsletter"])


def _token_digest(token: str) -> str:
    return hashlib.sha256(token.encode("utf-8")).hexdigest()


def _newsletter_cipher():
    key = settings.newsletter_pii_encryption_key
    if not key:
        raise HTTPException(status_code=503, detail="Newsletter privacy encryption is unavailable")
    try:
        return Fernet(key.encode("utf-8"))
    except (ValueError, TypeError) as exc:
        raise HTTPException(status_code=503, detail="Newsletter privacy encryption is unavailable") from exc


def _email_digest(email: str) -> str:
    key = settings.newsletter_pii_encryption_key.encode("utf-8")
    return hmac.new(
        key,
        email.strip().lower().encode("utf-8"),
        hashlib.sha256,
    ).hexdigest()


def _encrypt_email(email: str) -> str:
    return _newsletter_cipher().encrypt(email.strip().lower().encode("utf-8")).decode("ascii")


def _decrypt_email(ciphertext: str) -> str:
    try:
        return _newsletter_cipher().decrypt(ciphertext.encode("ascii")).decode("utf-8")
    except (InvalidToken, UnicodeDecodeError, ValueError) as exc:
        raise HTTPException(status_code=503, detail="Newsletter email data cannot be decrypted") from exc


def _subscription_message() -> NewsletterMessageResponse:
    return NewsletterMessageResponse(
        message="If the address can be subscribed, an email with confirmation instructions will be sent."
    )


@router.post("/subscribe", response_model=NewsletterMessageResponse, status_code=status.HTTP_202_ACCEPTED)
def subscribe_to_newsletter(
    payload: NewsletterSubscribeRequest,
    request: Request,
    db: Session = Depends(get_db),
) -> NewsletterMessageResponse:
    enforce_rate_limit(
        request,
        "newsletter:subscribe",
        limit=5 if settings.app_env == "production" else 1000,
        window_seconds=3600,
    )
    if not payload.consent:
        raise HTTPException(status_code=422, detail="Explicit newsletter consent is required")
    if not settings.smtp_host or not settings.smtp_from_email:
        raise HTTPException(
            status_code=503,
            detail="Newsletter confirmation email is temporarily unavailable",
        )

    email = str(payload.email).strip().lower()
    email_hash = _email_digest(email)
    subscription = db.scalar(
        select(NewsletterSubscription)
        .where(NewsletterSubscription.email_digest == email_hash)
        .with_for_update()
    )
    now = utc_now()
    if subscription is not None and subscription.status == "active":
        return _subscription_message()

    verification_token = secrets.token_urlsafe(32)
    unsubscribe_token = secrets.token_urlsafe(32)
    if subscription is None:
        subscription = NewsletterSubscription(
            email_digest=email_hash,
            email_ciphertext=_encrypt_email(email),
            status="pending",
            verification_token_digest=_token_digest(verification_token),
            verification_expires_at=now + timedelta(hours=24),
            unsubscribe_token_digest=_token_digest(unsubscribe_token),
            unsubscribe_token_ciphertext=_newsletter_cipher().encrypt(unsubscribe_token.encode("utf-8")).decode("ascii"),
            unsubscribe_token_ciphertext=_newsletter_cipher().encrypt(unsubscribe_token.encode("utf-8")).decode("ascii"),
            consent_at=now,
            confirmed_at=None,
            unsubscribed_at=None,
            created_at=now,
            updated_at=now,
        )
        db.add(subscription)
    else:
        subscription.status = "pending"
        subscription.email_ciphertext = _encrypt_email(email)
        subscription.verification_token_digest = _token_digest(verification_token)
        subscription.verification_expires_at = now + timedelta(hours=24)
        subscription.unsubscribe_token_digest = _token_digest(unsubscribe_token)
        subscription.unsubscribe_token_ciphertext = _newsletter_cipher().encrypt(unsubscribe_token.encode("utf-8")).decode("ascii")
        subscription.unsubscribe_token_ciphertext = _newsletter_cipher().encrypt(unsubscribe_token.encode("utf-8")).decode("ascii")
        subscription.consent_at = now
        subscription.confirmed_at = None
        subscription.unsubscribed_at = None
        subscription.updated_at = now

    try:
        db.flush()
    except IntegrityError:
        db.rollback()
        # A concurrent request may have created the same address. Do not reveal it.
        return _subscription_message()

    add_audit_event(
        db,
        action="newsletter.subscription_requested",
        resource_type="newsletter_subscription",
        resource_id=subscription.id,
        actor_type="system",
        metadata={"email_digest": email_hash, "consent_recorded": True},
        request_id=getattr(request.state, "request_id", None),
    )
    db.commit()

    base_url = settings.public_app_url.rstrip("/")
    confirm_url = base_url + "/newsletter/confirm?token=" + verification_token
    unsubscribe_url = base_url + "/newsletter/unsubscribe?token=" + unsubscribe_token
    body = (
        "You requested the Didban newsletter.\n\n"
        "Confirm your subscription using this link (valid for 24 hours):\n"
        + confirm_url
        + "\n\n"
        "If you did not request this, do not confirm. You can also cancel this request here:\n"
        + unsubscribe_url
        + "\n\n"
        "Your subscription will remain inactive until confirmation."
    )
    try:
        send_email(
            _decrypt_email(subscription.email_ciphertext),
            "Confirm your Didban newsletter subscription",
            body,
        )
    except EmailDeliveryError:
        subscription = db.get(NewsletterSubscription, subscription.id)
        if subscription is not None and subscription.status == "pending":
            subscription.verification_token_digest = None
            subscription.verification_expires_at = None
            subscription.unsubscribe_token_digest = None
            subscription.unsubscribe_token_ciphertext = None
            subscription.updated_at = utc_now()
            add_audit_event(
                db,
                action="newsletter.confirmation_delivery_failed",
                resource_type="newsletter_subscription",
                resource_id=subscription.id,
                actor_type="system",
                outcome="failure",
                metadata={"email_digest": email_hash},
                request_id=getattr(request.state, "request_id", None),
            )
            db.commit()
    return _subscription_message()


@router.post("/confirm", response_model=NewsletterMessageResponse)
def confirm_newsletter_subscription(
    payload: NewsletterTokenRequest,
    request: Request,
    db: Session = Depends(get_db),
) -> NewsletterMessageResponse:
    enforce_rate_limit(
        request,
        "newsletter:confirm",
        limit=10 if settings.app_env == "production" else 1000,
        window_seconds=900,
    )
    now = utc_now()
    subscription = db.scalar(
        select(NewsletterSubscription)
        .where(
            NewsletterSubscription.verification_token_digest == _token_digest(payload.token),
            NewsletterSubscription.status == "pending",
            NewsletterSubscription.verification_expires_at > now,
        )
        .with_for_update()
    )
    if subscription is None:
        raise HTTPException(status_code=400, detail="Newsletter confirmation token is invalid or expired")

    subscription.status = "active"
    subscription.confirmed_at = now
    subscription.verification_token_digest = None
    subscription.verification_expires_at = None
    subscription.updated_at = now
    add_audit_event(
        db,
        action="newsletter.subscription_confirmed",
        resource_type="newsletter_subscription",
        resource_id=subscription.id,
        actor_type="system",
        metadata={"email_digest": subscription.email_digest},
        request_id=getattr(request.state, "request_id", None),
    )
    db.commit()
    return NewsletterMessageResponse(message="Your newsletter subscription is confirmed.")


@router.post("/unsubscribe", response_model=NewsletterMessageResponse)
def unsubscribe_from_newsletter(
    payload: NewsletterTokenRequest,
    request: Request,
    db: Session = Depends(get_db),
) -> NewsletterMessageResponse:
    enforce_rate_limit(
        request,
        "newsletter:unsubscribe",
        limit=10 if settings.app_env == "production" else 1000,
        window_seconds=900,
    )
    subscription = db.scalar(
        select(NewsletterSubscription)
        .where(
            NewsletterSubscription.unsubscribe_token_digest == _token_digest(payload.token),
            NewsletterSubscription.status.in_(("pending", "active")),
        )
        .with_for_update()
    )
    if subscription is None:
        # Keep this operation non-enumerating for stale/invalid unsubscribe links.
        return NewsletterMessageResponse(message="If the link was valid, the newsletter subscription has been cancelled.")

    now = utc_now()
    subscription.status = "unsubscribed"
    subscription.unsubscribed_at = now
    subscription.verification_token_digest = None
    subscription.verification_expires_at = None
    subscription.unsubscribe_token_digest = None
    subscription.unsubscribe_token_ciphertext = None
    subscription.updated_at = now
    add_audit_event(
        db,
        action="newsletter.subscription_unsubscribed",
        resource_type="newsletter_subscription",
        resource_id=subscription.id,
        actor_type="system",
        metadata={"email_digest": subscription.email_digest},
        request_id=getattr(request.state, "request_id", None),
    )
    db.commit()
    return NewsletterMessageResponse(message="Your newsletter subscription has been cancelled.")
