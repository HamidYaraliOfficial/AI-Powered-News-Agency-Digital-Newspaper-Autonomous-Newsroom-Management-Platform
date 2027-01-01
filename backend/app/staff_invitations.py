import hashlib
import secrets
from datetime import datetime, timedelta, timezone

from fastapi import APIRouter, Depends, HTTPException, Request, status
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session, selectinload

from app.audit_service import add_audit_event
from app.config import settings
from app.database import get_db
from app.dependencies import require_roles
from app.email_service import EmailDeliveryError, send_email
from app.models import Role, StaffInvitation, User, UserRole, utc_now
from app.rate_limit import enforce_rate_limit
from app.schemas import (
    StaffInvitationAcceptRequest,
    StaffInvitationCreateRequest,
    StaffInvitationResponse,
    StaffInvitationRevokeRequest,
    UserResponse,
)
from app.security import hash_password


router = APIRouter(tags=["staff-invitations"])
ADMIN = require_roles("super_admin")
INVITABLE_ROLE_SLUGS = {
    "reporter",
    "section_editor",
    "fact_checker",
    "legal_reviewer",
    "editor_in_chief",
}


def _as_utc(value: datetime | None) -> datetime | None:
    if value is not None and value.tzinfo is None:
        return value.replace(tzinfo=timezone.utc)
    return value


def _invitation_response(db: Session, invitation: StaffInvitation) -> StaffInvitationResponse:
    role = db.get(Role, invitation.role_id)
    if role is None:
        raise HTTPException(status_code=500, detail="Invitation role is unavailable")
    return StaffInvitationResponse(
        id=invitation.id,
        email=invitation.email,
        role_slug=role.slug,
        created_by_user_id=invitation.created_by_user_id,
        accepted_by_user_id=invitation.accepted_by_user_id,
        created_at=invitation.created_at,
        expires_at=invitation.expires_at,
        accepted_at=invitation.accepted_at,
        revoked_at=invitation.revoked_at,
        revoke_reason=invitation.revoke_reason,
        delivery_status=invitation.delivery_status,
        delivery_updated_at=invitation.delivery_updated_at,
    )


def _audit(
    db: Session,
    *,
    request: Request,
    actor_user_id: str | None,
    action: str,
    invitation: StaffInvitation,
    metadata: dict | None = None,
) -> None:
    add_audit_event(
        db,
        action=action,
        resource_type="staff_invitation",
        resource_id=invitation.id,
        actor_user_id=actor_user_id,
        metadata=metadata or {},
        request_id=getattr(request.state, "request_id", None),
    )


def _generic_invalid_invitation() -> HTTPException:
    return HTTPException(
        status_code=status.HTTP_400_BAD_REQUEST,
        detail="Invitation is invalid, expired, revoked or already used",
    )


@router.get(
    "/api/admin/staff-invitations",
    response_model=list[StaffInvitationResponse],
)
def list_staff_invitations(
    db: Session = Depends(get_db),
    user: User = Depends(ADMIN),
) -> list[StaffInvitationResponse]:
    invitations = db.scalars(
        select(StaffInvitation)
        .order_by(StaffInvitation.created_at.desc())
        .limit(100)
    ).all()
    return [_invitation_response(db, invitation) for invitation in invitations]


@router.post(
    "/api/admin/staff-invitations",
    response_model=StaffInvitationResponse,
    status_code=status.HTTP_201_CREATED,
)
def create_staff_invitation(
    payload: StaffInvitationCreateRequest,
    request: Request,
    db: Session = Depends(get_db),
    user: User = Depends(ADMIN),
) -> StaffInvitationResponse:
    enforce_rate_limit(
        request,
        "staff-invitations:create:" + user.id,
        limit=20,
        window_seconds=3600,
    )
    normalized_email = str(payload.email).strip().lower()
    existing_user = db.scalar(select(User.id).where(User.email == normalized_email))
    if existing_user is not None:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="This email already has an account. Assign newsroom roles through RBAC after the user signs in.",
        )

    role_slug = payload.role_slug.strip().lower()
    if role_slug not in INVITABLE_ROLE_SLUGS:
        raise HTTPException(status_code=422, detail="This role cannot be granted by invitation")
    role = db.scalar(
        select(Role).where(Role.slug == role_slug, Role.is_active.is_(True))
    )
    if role is None:
        raise HTTPException(status_code=422, detail="The selected newsroom role is unavailable")

    now = utc_now()
    previous_invitations = db.scalars(
        select(StaffInvitation)
        .where(
            StaffInvitation.email == normalized_email,
            StaffInvitation.accepted_at.is_(None),
            StaffInvitation.revoked_at.is_(None),
        )
        .with_for_update()
    ).all()
    if any(
        previous.delivery_status == "sending"
        and (_as_utc(previous.expires_at) or now) > now
        for previous in previous_invitations
    ):
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="An invitation email for this address is still being submitted. Check its delivery state before issuing a replacement.",
        )

    for previous in previous_invitations:
        previous_expiry = _as_utc(previous.expires_at)
        previous.revoked_at = now
        previous.revoke_reason = (
            "Expired invitation superseded by a newer invitation."
            if previous_expiry is not None and previous_expiry <= now
            else "Superseded by a newer invitation."
        )
        _audit(
            db,
            request=request,
            actor_user_id=user.id,
            action="staff_invitation.superseded",
            invitation=previous,
            metadata={"new_role_slug": role_slug},
        )

    # Apply revocations before inserting the replacement so the conditional
    # unique index observes the old invitation as closed within this transaction.
    if previous_invitations:
        db.flush()

    raw_token = secrets.token_urlsafe(32)
    invitation = StaffInvitation(
        email=normalized_email,
        role_id=role.id,
        token_digest=hashlib.sha256(raw_token.encode("utf-8")).hexdigest(),
        created_by_user_id=user.id,
        created_at=now,
        expires_at=now + timedelta(days=payload.expires_in_days),
        delivery_status="sending",
    )
    db.add(invitation)
    try:
        db.flush()
    except IntegrityError as exc:
        db.rollback()
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="An active invitation for this email was created concurrently. Refresh the invitation list before retrying.",
        ) from exc
    _audit(
        db,
        request=request,
        actor_user_id=user.id,
        action="staff_invitation.created",
        invitation=invitation,
        metadata={
            "role_slug": role_slug,
            "expires_at": invitation.expires_at.isoformat(),
        },
    )
    db.commit()
    db.refresh(invitation)

    invitation_url = (
        settings.public_app_url.rstrip("/")
        + "/staff-invite?token="
        + raw_token
    )
    subject = "Invitation to join the newsroom"
    body = (
        "You have been invited to join the newsroom as: "
        + role.display_name
        + ".\n\n"
        + "This invitation expires at "
        + invitation.expires_at.isoformat()
        + ".\n\n"
        + "Accept the invitation using this one-time link:\n"
        + invitation_url
        + "\n\n"
        + "If you were not expecting this invitation, you can ignore this email."
    )
    try:
        send_email(normalized_email, subject, body)
        invitation.delivery_status = "sent"
    except EmailDeliveryError as exc:
        invitation.delivery_status = "unknown" if exc.outcome == "unknown" else "failed"
    except Exception:
        # A non-classified failure after the SMTP call starts must never trigger
        # an automatic duplicate send; expose the uncertain outcome to admins.
        invitation.delivery_status = "unknown"

    invitation.delivery_updated_at = utc_now()
    _audit(
        db,
        request=request,
        actor_user_id=user.id,
        action="staff_invitation.delivery_updated",
        invitation=invitation,
        metadata={"delivery_status": invitation.delivery_status},
    )
    db.commit()
    db.refresh(invitation)
    return _invitation_response(db, invitation)


@router.post(
    "/api/admin/staff-invitations/{invitation_id}/revoke",
    response_model=StaffInvitationResponse,
)
def revoke_staff_invitation(
    invitation_id: str,
    payload: StaffInvitationRevokeRequest,
    request: Request,
    db: Session = Depends(get_db),
    user: User = Depends(ADMIN),
) -> StaffInvitationResponse:
    invitation = db.scalar(
        select(StaffInvitation)
        .where(StaffInvitation.id == invitation_id)
        .with_for_update()
    )
    if invitation is None:
        raise HTTPException(status_code=404, detail="Invitation not found")
    if invitation.accepted_at is not None:
        raise HTTPException(status_code=409, detail="An accepted invitation cannot be revoked")
    if invitation.revoked_at is not None:
        raise HTTPException(status_code=409, detail="Invitation has already been revoked")
    expiry = _as_utc(invitation.expires_at)
    if expiry is None or expiry <= utc_now():
        raise HTTPException(status_code=409, detail="Expired invitations cannot be revoked")

    invitation.revoked_at = utc_now()
    invitation.revoke_reason = payload.reason.strip()
    _audit(
        db,
        request=request,
        actor_user_id=user.id,
        action="staff_invitation.revoked",
        invitation=invitation,
        metadata={"reason_length": len(invitation.revoke_reason)},
    )
    db.commit()
    db.refresh(invitation)
    return _invitation_response(db, invitation)


@router.post(
    "/api/auth/staff-invitations/accept",
    response_model=UserResponse,
    status_code=status.HTTP_201_CREATED,
)
def accept_staff_invitation(
    payload: StaffInvitationAcceptRequest,
    request: Request,
    db: Session = Depends(get_db),
) -> UserResponse:
    enforce_rate_limit(
        request,
        "staff-invitations:accept",
        limit=10,
        window_seconds=3600,
    )
    token = payload.token.strip()
    if not 32 <= len(token) <= 128:
        raise _generic_invalid_invitation()
    digest = hashlib.sha256(token.encode("utf-8")).hexdigest()
    invitation = db.scalar(
        select(StaffInvitation)
        .where(StaffInvitation.token_digest == digest)
        .with_for_update()
    )
    if invitation is None:
        raise _generic_invalid_invitation()

    expiry = _as_utc(invitation.expires_at)
    now = utc_now()
    if (
        invitation.accepted_at is not None
        or invitation.revoked_at is not None
        or expiry is None
        or expiry <= now
    ):
        raise _generic_invalid_invitation()

    role = db.scalar(
        select(Role).where(
            Role.id == invitation.role_id,
            Role.is_active.is_(True),
        )
    )
    if role is None or role.slug not in INVITABLE_ROLE_SLUGS:
        raise _generic_invalid_invitation()

    existing_user = db.scalar(
        select(User)
        .where(User.email == invitation.email)
        .with_for_update()
    )
    if existing_user is not None:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="This email already has an account. Sign in and ask an administrator to assign roles through RBAC.",
        )

    new_user = User(
        email=invitation.email,
        password_hash=hash_password(payload.password),
        role=role.slug,
        is_active=True,
        email_verified=True,
    )
    db.add(new_user)
    db.flush()
    db.add(
        UserRole(
            user_id=new_user.id,
            role_id=role.id,
            granted_by_user_id=invitation.created_by_user_id,
        )
    )
    invitation.accepted_at = now
    invitation.accepted_by_user_id = new_user.id
    add_audit_event(
        db,
        action="staff_invitation.accepted",
        resource_type="staff_invitation",
        resource_id=invitation.id,
        actor_user_id=new_user.id,
        metadata={"role_slug": role.slug},
        request_id=getattr(request.state, "request_id", None),
    )
    add_audit_event(
        db,
        action="auth.staff_account_created",
        resource_type="user",
        resource_id=new_user.id,
        actor_user_id=new_user.id,
        metadata={"role_slug": role.slug, "invitation_id": invitation.id},
        request_id=getattr(request.state, "request_id", None),
    )
    db.commit()
    db.refresh(new_user)
    return UserResponse.model_validate(new_user)
