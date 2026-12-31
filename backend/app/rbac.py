from datetime import datetime, timezone

from fastapi import APIRouter, Depends, HTTPException, Query, Request, status
from sqlalchemy import func, or_, select
from sqlalchemy.orm import Session

from app.audit_service import add_audit_event
from app.database import get_db
from app.dependencies import require_permissions
from app.models import Role, User, UserRole, utc_now
from app.rbac_service import assign_user_roles, get_role_catalog, get_user_role_assignments
from app.schemas import (
    RBACAssignRolesRequest,
    RBACRoleAssignmentResponse,
    RBACUserRoleUpdateResponse,
)


router = APIRouter(prefix="/api/admin/rbac", tags=["role-based access control"])


@router.get("/roles")
def list_rbac_roles(
    db: Session = Depends(get_db),
    user: User = Depends(require_permissions("users.roles.manage")),
) -> list[dict]:
    return get_role_catalog(db)





@router.get("/users")
def search_rbac_users(
    query: str = Query(min_length=3, max_length=254),
    limit: int = Query(default=20, ge=1, le=50),
    db: Session = Depends(get_db),
    user: User = Depends(require_permissions("users.roles.manage")),
) -> list[dict]:
    matches = db.scalars(
        select(User)
        .where(User.email.ilike("%" + query.strip().lower() + "%"))
        .order_by(User.email)
        .limit(limit)
    ).all()
    return [
        {
            "id": item.id,
            "email": item.email,
            "primary_role": item.role,
            "is_active": item.is_active,
        }
        for item in matches
    ]


@router.get("/users/{target_user_id}/roles", response_model=list[RBACRoleAssignmentResponse])
def list_user_role_assignments(
    target_user_id: str,
    db: Session = Depends(get_db),
    user: User = Depends(require_permissions("users.roles.manage")),
) -> list[dict]:
    target = db.get(User, target_user_id)
    if target is None:
        raise HTTPException(status_code=404, detail="User not found")
    return get_user_role_assignments(db, target)


@router.put("/users/{target_user_id}/roles", response_model=RBACUserRoleUpdateResponse)
def update_user_role_assignments(
    target_user_id: str,
    payload: RBACAssignRolesRequest,
    request: Request,
    db: Session = Depends(get_db),
    user: User = Depends(require_permissions("users.roles.manage")),
) -> RBACUserRoleUpdateResponse:
    target = db.scalar(
        select(User).where(User.id == target_user_id).with_for_update()
    )
    if target is None:
        raise HTTPException(status_code=404, detail="User not found")
    if len(set(payload.roles)) != len(payload.roles):
        raise HTTPException(status_code=422, detail="Duplicate role slugs are not allowed")
    if payload.expires_at is not None and (
        payload.expires_at.tzinfo is None or payload.expires_at.utcoffset() is None
    ):
        raise HTTPException(status_code=422, detail="expires_at must include a timezone offset")
    if payload.expires_at is not None and payload.expires_at <= datetime.now(timezone.utc):
        raise HTTPException(status_code=422, detail="expires_at must be in the future")

    assigned_slugs = list(dict.fromkeys(payload.roles))
    roles_exist = db.scalars(
        select(Role.slug).where(Role.slug.in_(assigned_slugs), Role.is_active.is_(True))
    ).all()
    if set(roles_exist) != set(assigned_slugs):
        missing = sorted(set(assigned_slugs) - set(roles_exist))
        raise HTTPException(status_code=422, detail="Unknown or inactive roles: " + ", ".join(missing))

    if "super_admin" not in assigned_slugs:
        active_super_admin_ids = db.scalars(
            select(UserRole.user_id)
            .join(Role, Role.id == UserRole.role_id)
            .join(User, User.id == UserRole.user_id)
            .where(
                Role.slug == "super_admin",
                Role.is_active.is_(True),
                User.is_active.is_(True),
                UserRole.revoked_at.is_(None),
                or_(UserRole.expires_at.is_(None), UserRole.expires_at > utc_now()),
            )
        ).all()
        if target.id in set(active_super_admin_ids) and len(set(active_super_admin_ids)) <= 1:
            raise HTTPException(
                status_code=409,
                detail="The last active super administrator cannot be removed",
            )

    if target.id == user.id and payload.primary_role != "super_admin":
        raise HTTPException(
            status_code=409,
            detail="A super administrator cannot remove their own primary administrative role",
        )

    assigned = assign_user_roles(
        db,
        target=target,
        role_slugs=assigned_slugs,
        actor=user,
        primary_role=payload.primary_role,
        expires_at=payload.expires_at.astimezone(timezone.utc) if payload.expires_at else None,
    )
    return RBACUserRoleUpdateResponse(
        user_id=target.id,
        primary_role=target.role,
        roles=assigned,
        message="Role assignments updated and audited.",
    )
