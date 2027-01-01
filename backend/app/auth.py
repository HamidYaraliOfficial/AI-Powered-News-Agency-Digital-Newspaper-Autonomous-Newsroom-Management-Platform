import secrets
import hashlib
import jwt
from datetime import timedelta, timezone
from hashlib import sha256
from hmac import new as hmac_new
from uuid import uuid4

from fastapi import APIRouter, Depends, HTTPException, Request, Response, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy import func, select, update
from sqlalchemy.orm import Session

from app.config import settings
from app.audit_service import add_audit_event
from app.rate_limit import enforce_rate_limit
from app.email_service import EmailDeliveryError, send_email
from app.database import get_db
from app.dependencies import get_current_user
from app.models import AuthActionToken, MfaLoginChallenge, MfaRecoveryCode, RefreshSession, Role, User, UserRole, utc_now
from app.schemas import (
    LoginRequest,
    RegisterRequest,
    TokenResponse,
    UserResponse,
    AuthSessionResponse,
    EmailVerificationRequest,
    EmailAddressRequest,
    PasswordResetRequest,
    GenericMessageResponse,
    MfaChallengeResponse,
    MfaLoginRequest,
    MfaSetupRequest,
    MfaSetupResponse,
    MfaEnableRequest,
    MfaDisableRequest,
    MfaRecoveryCodesResponse,
    MfaStatusResponse,
)
from app.mfa_service import (
    MFA_CHALLENGE_MINUTES,
    MFA_SETUP_MINUTES,
    MfaConfigurationError,
    build_provisioning_uri,
    create_mfa_challenge,
    decode_mfa_challenge,
    decrypt_mfa_secret,
    digest_recovery_code,
    encrypt_mfa_secret,
    generate_recovery_codes,
    generate_totp_secret,
    verify_totp_counter,
)
from app.security import (
    create_access_token,
    decode_access_token,
    digest_refresh_token,
    hash_password,
    new_csrf_token,
    new_refresh_token,
    verify_password,
)


router = APIRouter(prefix="/api/auth", tags=["authentication"])
_session_bearer = HTTPBearer(auto_error=True)

LOGIN_LOCKOUT_DURATION_MINUTES = (5, 15, 60)

# A random, process-local Argon2 hash equalizes the password-verification path
# for unknown email addresses. The secret plaintext is never persisted or logged.
_DUMMY_PASSWORD_HASH = hash_password(secrets.token_urlsafe(32))


def _as_utc(value):
    if value is not None and value.tzinfo is None:
        return value.replace(tzinfo=timezone.utc)
    return value


def _login_lockout_duration_minutes(failed_attempts: int) -> int | None:
    threshold = settings.auth_login_lockout_threshold
    if failed_attempts < threshold or failed_attempts % threshold != 0:
        return None
    tier = min(failed_attempts // threshold - 1, len(LOGIN_LOCKOUT_DURATION_MINUTES) - 1)
    return LOGIN_LOCKOUT_DURATION_MINUTES[tier]


def _cookie_options(path: str) -> dict:
    options = {
        "secure": settings.cookie_secure,
        "samesite": settings.cookie_samesite,
        "path": path,
    }
    if settings.cookie_domain:
        options["domain"] = settings.cookie_domain
    return options


def _set_auth_cookies(response: Response, refresh_token: str, csrf_token: str) -> None:
    response.set_cookie(
        key="refresh_token",
        value=refresh_token,
        httponly=True,
        max_age=settings.refresh_token_days * 24 * 60 * 60,
        **_cookie_options("/api/auth"),
    )
    response.set_cookie(
        key="csrf_token",
        value=csrf_token,
        httponly=False,
        max_age=settings.refresh_token_days * 24 * 60 * 60,
        **_cookie_options("/"),
    )


def _clear_auth_cookies(response: Response) -> None:
    response.delete_cookie(key="refresh_token", **_cookie_options("/api/auth"))
    response.delete_cookie(key="csrf_token", **_cookie_options("/"))


def _require_csrf(request: Request) -> None:
    cookie_value = request.cookies.get("csrf_token", "")
    header_value = request.headers.get("X-CSRF-Token", "")
    if not cookie_value or not header_value or not secrets.compare_digest(cookie_value, header_value):
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="CSRF validation failed")


def _make_refresh_session(
    db: Session,
    user_id: str,
    family_id: str | None = None,
) -> tuple[str, RefreshSession]:
    raw_token = new_refresh_token()
    record = RefreshSession(
        user_id=user_id,
        family_id=family_id or str(uuid4()),
        token_hash=digest_refresh_token(raw_token),
        expires_at=utc_now() + timedelta(days=settings.refresh_token_days),
    )
    db.add(record)
    db.flush()
    return raw_token, record


def _token_response(user: User, session_id: str) -> TokenResponse:
    return TokenResponse(
        access_token=create_access_token(user.id, session_id),
        expires_in=settings.access_token_minutes * 60,
        user=UserResponse.model_validate(user),
    )





def _create_action_token(
    db: Session,
    user: User,
    purpose: str,
    lifetime: timedelta,
) -> str:
    now = utc_now()
    db.execute(
        update(AuthActionToken)
        .where(
            AuthActionToken.user_id == user.id,
            AuthActionToken.purpose == purpose,
            AuthActionToken.consumed_at.is_(None),
        )
        .values(consumed_at=now)
    )
    raw_token = secrets.token_urlsafe(32)
    record = AuthActionToken(
        user_id=user.id,
        purpose=purpose,
        token_digest=hashlib.sha256(raw_token.encode("utf-8")).hexdigest(),
        expires_at=now + lifetime,
    )
    db.add(record)
    db.flush()
    return raw_token


def _valid_action_token(db: Session, raw_token: str, purpose: str) -> AuthActionToken | None:
    if not 32 <= len(raw_token) <= 128:
        return None
    digest = hashlib.sha256(raw_token.encode("utf-8")).hexdigest()
    record = db.scalar(
        select(AuthActionToken)
        .where(
            AuthActionToken.token_digest == digest,
            AuthActionToken.purpose == purpose,
        )
        .with_for_update()
    )
    if record is None or record.consumed_at is not None:
        return None
    expiry = record.expires_at
    if expiry.tzinfo is None:
        expiry = expiry.replace(tzinfo=timezone.utc)
    if expiry <= utc_now():
        return None
    return record


def _send_verification_email(user: User, raw_token: str) -> None:
    verification_url = settings.public_app_url.rstrip("/") + "/verify-email?token=" + raw_token
    send_email(
        user.email,
        "Verify your newsroom account",
        "Use the following link to verify your email address. This link expires in 24 hours.\n\n"
        + verification_url
        + "\n\nIf you did not create this account, you can ignore this message.",
    )


def _send_password_reset_email(user: User, raw_token: str) -> None:
    reset_url = settings.public_app_url.rstrip("/") + "/reset-password?token=" + raw_token
    send_email(
        user.email,
        "Reset your newsroom password",
        "Use the following link to reset your password. This link expires in 30 minutes.\n\n"
        + reset_url
        + "\n\nIf you did not request this change, ignore this message and secure your account.",
    )


@router.post("/register", response_model=UserResponse, status_code=status.HTTP_201_CREATED)
def register(payload: RegisterRequest, request: Request, db: Session = Depends(get_db)) -> UserResponse:
    normalized_email = str(payload.email).strip().lower()
    registration_limit = 10 if settings.app_env == "production" else 1000
    enforce_rate_limit(
        request,
        "auth:register",
        limit=registration_limit,
        window_seconds=3600,
    )
    existing = db.scalar(select(User).where(User.email == normalized_email))
    if existing:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="Account already exists")

    user = User(
        email=normalized_email,
        password_hash=hash_password(payload.password),
        role="reader",
    )
    db.add(user)
    db.flush()
    reader_role = db.scalar(select(Role).where(Role.slug == "reader"))
    if reader_role is not None:
        db.add(
            UserRole(
                user_id=user.id,
                role_id=reader_role.id,
            )
        )
    db.flush()
    verification_token = None
    if settings.require_email_verification or settings.smtp_host:
        verification_token = _create_action_token(
            db,
            user,
            "email_verification",
            timedelta(hours=24),
        )
    add_audit_event(
        db,
        action="auth.register",
        resource_type="user",
        resource_id=user.id,
        actor_user_id=user.id,
        request_id=getattr(request.state, "request_id", None),
    )
    db.commit()
    db.refresh(user)
    if verification_token:
        try:
            _send_verification_email(user, verification_token)
        except EmailDeliveryError:
            add_audit_event(
                db,
                action="auth.email_delivery_failed",
                resource_type="user",
                resource_id=user.id,
                actor_user_id=user.id,
                outcome="failure",
                metadata={"purpose": "email_verification"},
                request_id=getattr(request.state, "request_id", None),
            )
            db.commit()
            raise HTTPException(
                status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
                detail="Verification email could not be delivered. Request a new verification email.",
            )
    return UserResponse.model_validate(user)


@router.post("/login", response_model=TokenResponse | MfaChallengeResponse)
def login(payload: LoginRequest, response: Response, request: Request, db: Session = Depends(get_db)) -> TokenResponse | MfaChallengeResponse:
    normalized_email = str(payload.email).strip().lower()
    login_ip_limit = 20 if settings.app_env == "production" else 1000
    login_identity_limit = 5 if settings.app_env == "production" else 1000
    enforce_rate_limit(
        request,
        "auth:login:ip",
        limit=login_ip_limit,
        window_seconds=900,
    )
    identity_fingerprint = hmac_new(
        settings.jwt_secret_key.encode("utf-8"),
        normalized_email.encode("utf-8"),
        sha256,
    ).hexdigest()
    client_host = request.client.host if request.client else "unknown"
    client_fingerprint = hmac_new(
        settings.jwt_secret_key.encode("utf-8"),
        client_host.encode("utf-8"),
        sha256,
    ).hexdigest()
    enforce_rate_limit(
        request,
        "auth:login:identity:" + identity_fingerprint,
        limit=login_identity_limit,
        window_seconds=900,
    )
    # Lock the account row so failed-attempt counters remain consistent across
    # multiple API workers. The response is intentionally identical for locked,
    # unknown, inactive and incorrect-password accounts.
    user = db.scalar(
        select(User)
        .where(User.email == normalized_email)
        .with_for_update()
    )
    now = utc_now()
    locked_until = _as_utc(user.login_locked_until) if user is not None else None
    if user is not None and user.is_active and locked_until is not None and locked_until > now:
        # Keep locked-account response timing close to unknown-account timing;
        # do not verify against the real password hash while a lock is active.
        verify_password(payload.password, _DUMMY_PASSWORD_HASH)
        add_audit_event(
            db,
            action="auth.login_blocked_lockout",
            resource_type="user",
            resource_id=user.id,
            outcome="denied",
            metadata={
                "reason": "account_temporarily_locked",
                "account_fingerprint": identity_fingerprint,
                "client_fingerprint": client_fingerprint,
                "remaining_seconds": max(1, int((locked_until - now).total_seconds())),
            },
            request_id=getattr(request.state, "request_id", None),
        )
        db.commit()
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid email or password")

    candidate_password_hash = user.password_hash if user is not None else _DUMMY_PASSWORD_HASH
    password_valid = verify_password(payload.password, candidate_password_hash)
    if user is None or not user.is_active or not password_valid:
        failed_attempts = None
        lockout_minutes = None
        action = "auth.login_failed"
        if user is not None and user.is_active:
            last_failed_at = _as_utc(user.login_last_failed_at)
            if (
                last_failed_at is not None
                and now - last_failed_at >= timedelta(minutes=settings.auth_login_failure_reset_minutes)
            ):
                user.login_failed_attempts = 0

            user.login_failed_attempts += 1
            user.login_last_failed_at = now
            failed_attempts = user.login_failed_attempts
            lockout_minutes = _login_lockout_duration_minutes(failed_attempts)
            if lockout_minutes is not None:
                user.login_locked_until = now + timedelta(minutes=lockout_minutes)
                action = "auth.login_locked"

        add_audit_event(
            db,
            action=action,
            resource_type="user",
            resource_id=user.id if user is not None else None,
            outcome="failure",
            metadata={
                "reason": "invalid_credentials",
                "account_fingerprint": identity_fingerprint,
                "client_fingerprint": client_fingerprint,
                "failed_attempt_count": failed_attempts,
                "lockout_minutes": lockout_minutes,
            },
            request_id=getattr(request.state, "request_id", None),
        )
        db.commit()
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid email or password")

    # A successful password check resets the progressive lockout state before
    # email verification or MFA continuation.
    user.login_failed_attempts = 0
    user.login_locked_until = None
    user.login_last_failed_at = None

    if settings.require_email_verification and not user.email_verified:
        add_audit_event(
            db,
            action="auth.login_blocked_unverified",
            resource_type="user",
            resource_id=user.id,
            actor_user_id=user.id,
            outcome="denied",
            metadata={"reason": "email_not_verified"},
            request_id=getattr(request.state, "request_id", None),
        )
        db.commit()
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Email verification is required before signing in",
        )

    if user.mfa_enabled:
        challenge_token, challenge_id, challenge_expires = create_mfa_challenge(user.id)
        db.add(
            MfaLoginChallenge(
                id=challenge_id,
                user_id=user.id,
                expires_at=challenge_expires,
                failed_attempts=0,
            )
        )
        add_audit_event(
            db,
            action="auth.mfa_challenge_issued",
            resource_type="user",
            resource_id=user.id,
            actor_user_id=user.id,
            request_id=getattr(request.state, "request_id", None),
        )
        db.commit()
        return MfaChallengeResponse(
            challenge_token=challenge_token,
            expires_in=MFA_CHALLENGE_MINUTES * 60,
        )

    refresh_token, refresh_session = _make_refresh_session(db, user.id)
    add_audit_event(
        db,
        action="auth.login",
        resource_type="refresh_session",
        resource_id=refresh_session.id,
        actor_user_id=user.id,
        request_id=getattr(request.state, "request_id", None),
    )
    db.commit()
    db.refresh(refresh_session)

    csrf_token = new_csrf_token()
    _set_auth_cookies(response, refresh_token, csrf_token)
    return _token_response(user, refresh_session.id)




@router.post("/login/mfa", response_model=TokenResponse)
def complete_mfa_login(
    payload: MfaLoginRequest,
    response: Response,
    request: Request,
    db: Session = Depends(get_db),
) -> TokenResponse:
    enforce_rate_limit(
        request,
        "auth:mfa:login",
        limit=10 if settings.app_env == "production" else 1000,
        window_seconds=900,
    )
    try:
        challenge = decode_mfa_challenge(payload.challenge_token)
    except jwt.InvalidTokenError:
        raise HTTPException(status_code=401, detail="MFA challenge is invalid or expired")

    challenge_record = db.scalar(
        select(MfaLoginChallenge)
        .where(MfaLoginChallenge.id == challenge["jti"])
        .with_for_update()
    )
    user = db.scalar(select(User).where(User.id == challenge["sub"]).with_for_update())
    if (
        challenge_record is None
        or user is None
        or challenge_record.user_id != user.id
        or challenge_record.consumed_at is not None
        or not user.is_active
        or not user.mfa_enabled
    ):
        raise HTTPException(status_code=401, detail="MFA challenge is invalid or expired")

    expiry = challenge_record.expires_at
    if expiry.tzinfo is None:
        expiry = expiry.replace(tzinfo=timezone.utc)
    if expiry <= utc_now() or challenge_record.failed_attempts >= 5:
        challenge_record.consumed_at = utc_now()
        db.commit()
        raise HTTPException(status_code=401, detail="MFA challenge is invalid or expired")

    verified_by_recovery = False
    accepted_counter: int | None = None
    try:
        if user.mfa_secret_ciphertext:
            totp_secret = decrypt_mfa_secret(user.mfa_secret_ciphertext)
            accepted_counter = verify_totp_counter(
                totp_secret, payload.code, last_counter=user.mfa_last_counter
            )
            valid = accepted_counter is not None
        else:
            valid = False
    except MfaConfigurationError:
        raise HTTPException(status_code=503, detail="MFA secret is unavailable; contact an administrator")

    recovery_record = None
    if not valid:
        recovery_record = db.scalar(
            select(MfaRecoveryCode)
            .where(
                MfaRecoveryCode.user_id == user.id,
                MfaRecoveryCode.token_digest == digest_recovery_code(payload.code),
                MfaRecoveryCode.used_at.is_(None),
            )
            .with_for_update()
        )
        valid = recovery_record is not None
        verified_by_recovery = valid

    if not valid:
        challenge_record.failed_attempts += 1
        if challenge_record.failed_attempts >= 5:
            challenge_record.consumed_at = utc_now()
        db.commit()
        raise HTTPException(status_code=401, detail="MFA verification failed")

    if recovery_record is not None:
        recovery_record.used_at = utc_now()
    if accepted_counter is not None:
        user.mfa_last_counter = accepted_counter
    challenge_record.consumed_at = utc_now()
    refresh_token, refresh_session = _make_refresh_session(db, user.id)
    add_audit_event(
        db,
        action="auth.mfa_login",
        resource_type="refresh_session",
        resource_id=refresh_session.id,
        actor_user_id=user.id,
        metadata={"recovery_code_used": verified_by_recovery},
        request_id=getattr(request.state, "request_id", None),
    )
    db.commit()
    db.refresh(refresh_session)

    _set_auth_cookies(response, refresh_token, new_csrf_token())
    return _token_response(user, refresh_session.id)


@router.post("/mfa/setup", response_model=MfaSetupResponse)
def setup_mfa(
    payload: MfaSetupRequest,
    request: Request,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
) -> MfaSetupResponse:
    user = db.scalar(select(User).where(User.id == user.id).with_for_update())
    if user is None or not user.is_active:
        raise HTTPException(status_code=401, detail="Account is unavailable")
    if not verify_password(payload.password, user.password_hash):
        raise HTTPException(status_code=401, detail="Password verification failed")
    if user.mfa_enabled:
        raise HTTPException(status_code=409, detail="MFA is already enabled")
    try:
        secret = generate_totp_secret()
        user.mfa_pending_secret_ciphertext = encrypt_mfa_secret(secret)
        user.mfa_pending_created_at = utc_now()
        add_audit_event(
            db,
            action="auth.mfa_setup_started",
            resource_type="user",
            resource_id=user.id,
            actor_user_id=user.id,
            request_id=getattr(request.state, "request_id", None),
        )
        db.commit()
    except MfaConfigurationError:
        db.rollback()
        raise HTTPException(status_code=503, detail="MFA encryption is not configured")
    return MfaSetupResponse(
        secret=secret,
        provisioning_uri=build_provisioning_uri(secret, user.email),
        expires_in=MFA_SETUP_MINUTES * 60,
    )


@router.post("/mfa/enable", response_model=MfaRecoveryCodesResponse)
def enable_mfa(
    payload: MfaEnableRequest,
    request: Request,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
) -> MfaRecoveryCodesResponse:
    user = db.scalar(select(User).where(User.id == user.id).with_for_update())
    if user is None or not user.is_active:
        raise HTTPException(status_code=401, detail="Account is unavailable")
    if not verify_password(payload.password, user.password_hash):
        raise HTTPException(status_code=401, detail="Password verification failed")
    if user.mfa_enabled or not user.mfa_pending_secret_ciphertext or not user.mfa_pending_created_at:
        raise HTTPException(status_code=409, detail="No pending MFA setup is available")
    pending_at = user.mfa_pending_created_at
    if pending_at.tzinfo is None:
        pending_at = pending_at.replace(tzinfo=timezone.utc)
    if pending_at + timedelta(minutes=MFA_SETUP_MINUTES) <= utc_now():
        user.mfa_pending_secret_ciphertext = None
        user.mfa_pending_created_at = None
        db.commit()
        raise HTTPException(status_code=400, detail="MFA setup has expired; start again")
    try:
        secret = decrypt_mfa_secret(user.mfa_pending_secret_ciphertext)
    except MfaConfigurationError:
        raise HTTPException(status_code=503, detail="MFA secret is unavailable")
    accepted_counter = verify_totp_counter(secret, payload.code)
    if accepted_counter is None:
        raise HTTPException(status_code=400, detail="Authenticator code is invalid")

    raw_codes, code_digests = generate_recovery_codes()
    db.query(MfaRecoveryCode).filter(MfaRecoveryCode.user_id == user.id).delete()
    for digest in code_digests:
        db.add(MfaRecoveryCode(user_id=user.id, token_digest=digest))
    user.mfa_secret_ciphertext = user.mfa_pending_secret_ciphertext
    user.mfa_last_counter = accepted_counter
    user.mfa_pending_secret_ciphertext = None
    user.mfa_pending_created_at = None
    user.mfa_enabled = True
    add_audit_event(
        db,
        action="auth.mfa_enabled",
        resource_type="user",
        resource_id=user.id,
        actor_user_id=user.id,
        metadata={"recovery_codes_issued": len(raw_codes)},
        request_id=getattr(request.state, "request_id", None),
    )
    db.commit()
    return MfaRecoveryCodesResponse(
        recovery_codes=raw_codes,
        message="MFA is enabled. Store these recovery codes securely; they are shown only once.",
    )


@router.get("/mfa/status", response_model=MfaStatusResponse)
def mfa_status(
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
) -> MfaStatusResponse:
    remaining = db.scalar(
        select(func.count()).select_from(MfaRecoveryCode).where(
            MfaRecoveryCode.user_id == user.id,
            MfaRecoveryCode.used_at.is_(None),
        )
    ) or 0
    return MfaStatusResponse(enabled=user.mfa_enabled, remaining_recovery_codes=remaining)


@router.post("/mfa/recovery-codes", response_model=MfaRecoveryCodesResponse)
def regenerate_recovery_codes(
    payload: MfaEnableRequest,
    request: Request,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
) -> MfaRecoveryCodesResponse:
    user = db.scalar(select(User).where(User.id == user.id).with_for_update())
    if user is None or not user.is_active:
        raise HTTPException(status_code=401, detail="Account is unavailable")
    if not user.mfa_enabled or not user.mfa_secret_ciphertext:
        raise HTTPException(status_code=409, detail="MFA is not enabled")
    if not verify_password(payload.password, user.password_hash):
        raise HTTPException(status_code=401, detail="Password verification failed")
    try:
        secret = decrypt_mfa_secret(user.mfa_secret_ciphertext)
    except MfaConfigurationError:
        raise HTTPException(status_code=503, detail="MFA secret is unavailable")
    accepted_counter = verify_totp_counter(
        secret, payload.code, last_counter=user.mfa_last_counter
    )
    if accepted_counter is None:
        raise HTTPException(status_code=401, detail="Authenticator code is invalid")
    raw_codes, code_digests = generate_recovery_codes()
    db.query(MfaRecoveryCode).filter(MfaRecoveryCode.user_id == user.id).delete()
    for digest in code_digests:
        db.add(MfaRecoveryCode(user_id=user.id, token_digest=digest))
    user.mfa_last_counter = accepted_counter
    add_audit_event(
        db,
        action="auth.mfa_recovery_codes_regenerated",
        resource_type="user",
        resource_id=user.id,
        actor_user_id=user.id,
        metadata={"recovery_codes_issued": len(raw_codes)},
        request_id=getattr(request.state, "request_id", None),
    )
    db.commit()
    return MfaRecoveryCodesResponse(
        recovery_codes=raw_codes,
        message="New recovery codes generated. Previous codes are no longer valid.",
    )


@router.post("/mfa/disable", response_model=GenericMessageResponse)
def disable_mfa(
    payload: MfaDisableRequest,
    request: Request,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
) -> GenericMessageResponse:
    user = db.scalar(select(User).where(User.id == user.id).with_for_update())
    if user is None or not user.is_active:
        raise HTTPException(status_code=401, detail="Account is unavailable")
    if not user.mfa_enabled or not user.mfa_secret_ciphertext:
        raise HTTPException(status_code=409, detail="MFA is not enabled")
    if not verify_password(payload.password, user.password_hash):
        raise HTTPException(status_code=401, detail="Password verification failed")
    try:
        secret = decrypt_mfa_secret(user.mfa_secret_ciphertext)
    except MfaConfigurationError:
        raise HTTPException(status_code=503, detail="MFA secret is unavailable")
    accepted_counter = verify_totp_counter(
        secret, payload.code, last_counter=user.mfa_last_counter
    )
    if accepted_counter is None:
        raise HTTPException(status_code=401, detail="Authenticator code is invalid")

    user.mfa_enabled = False
    user.mfa_secret_ciphertext = None
    user.mfa_last_counter = None
    user.mfa_pending_secret_ciphertext = None
    user.mfa_pending_created_at = None
    db.query(MfaRecoveryCode).filter(MfaRecoveryCode.user_id == user.id).delete()
    db.execute(
        update(RefreshSession)
        .where(
            RefreshSession.user_id == user.id,
            RefreshSession.revoked_at.is_(None),
        )
        .values(revoked_at=utc_now())
    )
    add_audit_event(
        db,
        action="auth.mfa_disabled",
        resource_type="user",
        resource_id=user.id,
        actor_user_id=user.id,
        request_id=getattr(request.state, "request_id", None),
    )
    db.commit()
    return GenericMessageResponse(message="MFA disabled. All existing sessions have been revoked; sign in again.")



@router.post("/refresh", response_model=TokenResponse)
def refresh(
    request: Request,
    response: Response,
    db: Session = Depends(get_db),
) -> TokenResponse:
    _require_csrf(request)
    raw_token = request.cookies.get("refresh_token")
    if not raw_token:
        _clear_auth_cookies(response)
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Refresh session unavailable")

    record = db.scalar(
        select(RefreshSession)
        .where(RefreshSession.token_hash == digest_refresh_token(raw_token))
        .with_for_update()
    )
    if record is None:
        _clear_auth_cookies(response)
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Refresh session unavailable")

    now = utc_now()
    if record.revoked_at is not None:
        db.execute(
            update(RefreshSession)
            .where(
                RefreshSession.family_id == record.family_id,
                RefreshSession.revoked_at.is_(None),
            )
            .values(revoked_at=now)
        )
        add_audit_event(
            db,
            action="auth.refresh_reuse_detected",
            resource_type="refresh_session",
            resource_id=record.id,
            actor_user_id=record.user_id,
            outcome="denied",
            request_id=getattr(request.state, "request_id", None),
        )
        db.commit()
        _clear_auth_cookies(response)
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Refresh token reuse detected")

    expiry = record.expires_at
    if expiry.tzinfo is None:
        expiry = expiry.replace(tzinfo=timezone.utc)
    if expiry <= now:
        record.revoked_at = now
        db.commit()
        _clear_auth_cookies(response)
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Refresh session expired")

    user = db.get(User, record.user_id)
    if user is None or not user.is_active:
        record.revoked_at = now
        db.commit()
        _clear_auth_cookies(response)
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Refresh session unavailable")

    new_raw_token, replacement = _make_refresh_session(db, user.id, record.family_id)
    record.revoked_at = now
    record.replaced_by_id = replacement.id
    add_audit_event(
        db,
        action="auth.refresh_rotated",
        resource_type="refresh_session",
        resource_id=replacement.id,
        actor_user_id=user.id,
        metadata={"previous_session_id": record.id},
        request_id=getattr(request.state, "request_id", None),
    )
    db.commit()

    csrf_token = new_csrf_token()
    _set_auth_cookies(response, new_raw_token, csrf_token)
    return _token_response(user, replacement.id)


@router.post("/logout", status_code=status.HTTP_204_NO_CONTENT)
def logout(request: Request, response: Response, db: Session = Depends(get_db)) -> Response:
    _require_csrf(request)
    raw_token = request.cookies.get("refresh_token")
    if raw_token:
        record = db.scalar(
            select(RefreshSession).where(
                RefreshSession.token_hash == digest_refresh_token(raw_token)
            )
        )
        if record is not None and record.revoked_at is None:
            record.revoked_at = utc_now()
            add_audit_event(
                db,
                action="auth.logout",
                resource_type="refresh_session",
                resource_id=record.id,
                actor_user_id=record.user_id,
                request_id=getattr(request.state, "request_id", None),
            )
            db.commit()
    _clear_auth_cookies(response)
    response.status_code = status.HTTP_204_NO_CONTENT
    return response







@router.post("/verify-email", response_model=GenericMessageResponse)
def verify_email(
    payload: EmailVerificationRequest,
    request: Request,
    db: Session = Depends(get_db),
) -> GenericMessageResponse:
    enforce_rate_limit(request, "auth:verify-email", limit=10 if settings.app_env == "production" else 1000, window_seconds=900)
    token_record = _valid_action_token(db, payload.token, "email_verification")
    if token_record is None:
        raise HTTPException(status_code=400, detail="Verification token is invalid or expired")
    user = db.get(User, token_record.user_id)
    if user is None or not user.is_active:
        raise HTTPException(status_code=400, detail="Verification token is invalid or expired")
    token_record.consumed_at = utc_now()
    user.email_verified = True
    add_audit_event(
        db,
        action="auth.email_verified",
        resource_type="user",
        resource_id=user.id,
        actor_user_id=user.id,
        request_id=getattr(request.state, "request_id", None),
    )
    db.commit()
    return GenericMessageResponse(message="Email address verified. You can now sign in.")


@router.post("/verification/resend", response_model=GenericMessageResponse)
def resend_verification(
    payload: EmailAddressRequest,
    request: Request,
    db: Session = Depends(get_db),
) -> GenericMessageResponse:
    enforce_rate_limit(request, "auth:verification-resend", limit=5 if settings.app_env == "production" else 1000, window_seconds=3600)
    normalized_email = str(payload.email).strip().lower()
    user = db.scalar(select(User).where(User.email == normalized_email))
    token = None
    if user is not None and user.is_active and not user.email_verified and settings.smtp_host:
        token = _create_action_token(db, user, "email_verification", timedelta(hours=24))
        add_audit_event(
            db,
            action="auth.email_verification_resent",
            resource_type="user",
            resource_id=user.id,
            actor_user_id=user.id,
            request_id=getattr(request.state, "request_id", None),
        )
        db.commit()
        try:
            _send_verification_email(user, token)
        except EmailDeliveryError:
            add_audit_event(
                db,
                action="auth.email_delivery_failed",
                resource_type="user",
                resource_id=user.id,
                actor_user_id=user.id,
                outcome="failure",
                metadata={"purpose": "email_verification"},
                request_id=getattr(request.state, "request_id", None),
            )
            db.commit()
    return GenericMessageResponse(
        message="If the account requires verification, a verification email will be sent."
    )


@router.post("/password/forgot", response_model=GenericMessageResponse)
def request_password_reset(
    payload: EmailAddressRequest,
    request: Request,
    db: Session = Depends(get_db),
) -> GenericMessageResponse:
    enforce_rate_limit(request, "auth:password-forgot", limit=5 if settings.app_env == "production" else 1000, window_seconds=3600)
    normalized_email = str(payload.email).strip().lower()
    user = db.scalar(select(User).where(User.email == normalized_email))
    if user is not None and user.is_active and settings.smtp_host:
        token = _create_action_token(db, user, "password_reset", timedelta(minutes=30))
        add_audit_event(
            db,
            action="auth.password_reset_requested",
            resource_type="user",
            resource_id=user.id,
            actor_user_id=user.id,
            request_id=getattr(request.state, "request_id", None),
        )
        db.commit()
        try:
            _send_password_reset_email(user, token)
        except EmailDeliveryError:
            add_audit_event(
                db,
                action="auth.email_delivery_failed",
                resource_type="user",
                resource_id=user.id,
                actor_user_id=user.id,
                outcome="failure",
                metadata={"purpose": "password_reset"},
                request_id=getattr(request.state, "request_id", None),
            )
            db.commit()
    return GenericMessageResponse(
        message="If an account exists for this address, password reset instructions will be sent."
    )


@router.post("/password/reset", response_model=GenericMessageResponse)
def reset_password(
    payload: PasswordResetRequest,
    request: Request,
    db: Session = Depends(get_db),
) -> GenericMessageResponse:
    enforce_rate_limit(request, "auth:password-reset", limit=10 if settings.app_env == "production" else 1000, window_seconds=3600)
    token_record = _valid_action_token(db, payload.token, "password_reset")
    if token_record is None:
        raise HTTPException(status_code=400, detail="Password reset token is invalid or expired")
    user = db.get(User, token_record.user_id)
    if user is None or not user.is_active:
        raise HTTPException(status_code=400, detail="Password reset token is invalid or expired")

    token_record.consumed_at = utc_now()
    user.password_hash = hash_password(payload.new_password)
    user.login_failed_attempts = 0
    user.login_locked_until = None
    user.login_last_failed_at = None
    revoked_at = utc_now()
    db.execute(
        update(RefreshSession)
        .where(
            RefreshSession.user_id == user.id,
            RefreshSession.revoked_at.is_(None),
        )
        .values(revoked_at=revoked_at)
    )
    add_audit_event(
        db,
        action="auth.password_reset_completed",
        resource_type="user",
        resource_id=user.id,
        actor_user_id=user.id,
        request_id=getattr(request.state, "request_id", None),
    )
    db.commit()
    return GenericMessageResponse(message="Password reset successfully. Sign in with your new password.")


@router.get("/sessions", response_model=list[AuthSessionResponse])
def list_sessions(
    credentials: HTTPAuthorizationCredentials = Depends(_session_bearer),
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
) -> list[AuthSessionResponse]:
    current_session_id = decode_access_token(credentials.credentials)["sid"]
    records = db.scalars(
        select(RefreshSession)
        .where(RefreshSession.user_id == user.id)
        .order_by(RefreshSession.created_at.desc())
        .limit(100)
    ).all()
    return [
        AuthSessionResponse(
            id=record.id,
            created_at=record.created_at,
            expires_at=record.expires_at,
            revoked_at=record.revoked_at,
            is_current=record.id == current_session_id,
        )
        for record in records
    ]


@router.delete("/sessions/{session_id}", status_code=status.HTTP_204_NO_CONTENT)
def revoke_session(
    session_id: str,
    request: Request,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
) -> Response:
    record = db.get(RefreshSession, session_id)
    if record is None or record.user_id != user.id:
        raise HTTPException(status_code=404, detail="Session not found")
    if record.revoked_at is None:
        record.revoked_at = utc_now()
        add_audit_event(
            db,
            action="auth.session_revoked",
            resource_type="refresh_session",
            resource_id=record.id,
            actor_user_id=user.id,
            metadata={"scope": "single_session"},
            request_id=getattr(request.state, "request_id", None),
        )
        db.commit()
    response = Response(status_code=status.HTTP_204_NO_CONTENT)
    return response


@router.post("/sessions/revoke-all", status_code=status.HTTP_204_NO_CONTENT)
def revoke_all_sessions(
    request: Request,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
) -> Response:
    revoked_at = utc_now()
    result = db.execute(
        update(RefreshSession)
        .where(
            RefreshSession.user_id == user.id,
            RefreshSession.revoked_at.is_(None),
        )
        .values(revoked_at=revoked_at)
    )
    add_audit_event(
        db,
        action="auth.sessions_revoked_all",
        resource_type="user",
        resource_id=user.id,
        actor_user_id=user.id,
        metadata={"revoked_session_count": result.rowcount or 0},
        request_id=getattr(request.state, "request_id", None),
    )
    db.commit()
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.get("/me", response_model=UserResponse)
def me(user: User = Depends(get_current_user)) -> UserResponse:
    return UserResponse.model_validate(user)


@router.get("/me/roles", response_model=list[str])
def me_roles(
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
) -> list[str]:
    """Return only the caller's active normalized roles for role-aware clients."""
    from app.rbac_service import active_role_slugs

    return sorted(active_role_slugs(db, user))
