import secrets
from datetime import timedelta, timezone
from uuid import uuid4

from fastapi import APIRouter, Depends, HTTPException, Request, Response, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy import select, update
from sqlalchemy.orm import Session

from app.config import settings
from app.audit_service import add_audit_event
from app.rate_limit import enforce_rate_limit
from app.database import get_db
from app.dependencies import get_current_user
from app.models import RefreshSession, User, utc_now
from app.schemas import LoginRequest, RegisterRequest, TokenResponse, UserResponse, AuthSessionResponse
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
    return UserResponse.model_validate(user)


@router.post("/login", response_model=TokenResponse)
def login(payload: LoginRequest, response: Response, request: Request, db: Session = Depends(get_db)) -> TokenResponse:
    normalized_email = str(payload.email).strip().lower()
    login_ip_limit = 20 if settings.app_env == "production" else 1000
    login_identity_limit = 5 if settings.app_env == "production" else 1000
    enforce_rate_limit(
        request,
        "auth:login:ip",
        limit=login_ip_limit,
        window_seconds=900,
    )
    from hashlib import sha256
    from hmac import new as hmac_new
    identity_fingerprint = hmac_new(
        settings.jwt_secret_key.encode("utf-8"),
        normalized_email.encode("utf-8"),
        sha256,
    ).hexdigest()
    enforce_rate_limit(
        request,
        "auth:login:identity:" + identity_fingerprint,
        limit=login_identity_limit,
        window_seconds=900,
    )
    user = db.scalar(select(User).where(User.email == normalized_email))
    if user is None or not verify_password(payload.password, user.password_hash) or not user.is_active:
        add_audit_event(
            db,
            action="auth.login_failed",
            resource_type="user",
            outcome="failure",
            metadata={"reason": "invalid_credentials"},
            request_id=getattr(request.state, "request_id", None),
        )
        db.commit()
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid email or password")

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
