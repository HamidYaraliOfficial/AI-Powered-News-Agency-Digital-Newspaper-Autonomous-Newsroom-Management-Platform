from collections.abc import Callable
from datetime import timezone

import jwt
from fastapi import Depends, HTTPException, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy.orm import Session

from app.database import get_db
from app.models import RefreshSession, User, utc_now
from app.security import decode_access_token


_bearer = HTTPBearer(auto_error=False)


def get_current_user(
    credentials: HTTPAuthorizationCredentials | None = Depends(_bearer),
    db: Session = Depends(get_db),
) -> User:
    unauthorized = HTTPException(
        status_code=status.HTTP_401_UNAUTHORIZED,
        detail="Authentication required",
        headers={"WWW-Authenticate": "Bearer"},
    )
    if credentials is None or credentials.scheme.lower() != "bearer":
        raise unauthorized

    try:
        payload = decode_access_token(credentials.credentials)
    except jwt.InvalidTokenError:
        raise unauthorized

    session_record = db.get(RefreshSession, payload["sid"])
    if (
        session_record is None
        or session_record.revoked_at is not None
        or session_record.user_id != payload["sub"]
    ):
        raise unauthorized

    expiry = session_record.expires_at
    if expiry.tzinfo is None:
        expiry = expiry.replace(tzinfo=timezone.utc)
    if expiry <= utc_now():
        raise unauthorized

    user = db.get(User, payload["sub"])
    if user is None or not user.is_active:
        raise unauthorized
    return user


def require_roles(*allowed_roles: str) -> Callable:
    def role_guard(user: User = Depends(get_current_user)) -> User:
        if user.role not in allowed_roles:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Insufficient permissions",
            )
        return user

    return role_guard



def require_roles(*allowed_roles: str):
    """Require at least one active normalized role, with legacy primary-role fallback."""
    from fastapi import Depends, HTTPException, status
    from sqlalchemy.orm import Session
    from app.database import get_db
    from app.rbac_service import active_role_slugs

    allowed = set(allowed_roles)

    def dependency(
        user: User = Depends(get_current_user),
        db: Session = Depends(get_db),
    ) -> User:
        if not active_role_slugs(db, user).intersection(allowed):
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Insufficient role privileges",
            )
        return user

    return dependency


def require_permissions(*permission_slugs: str):
    """Require every named permission granted through active normalized roles."""
    from fastapi import Depends, HTTPException, status
    from sqlalchemy.orm import Session
    from app.database import get_db
    from app.rbac_service import active_permission_slugs

    required = set(permission_slugs)

    def dependency(
        user: User = Depends(get_current_user),
        db: Session = Depends(get_db),
    ) -> User:
        if user.role == "super_admin":
            return user
        granted = active_permission_slugs(db, user)
        if not required.issubset(granted):
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Insufficient permissions",
            )
        return user

    return dependency
