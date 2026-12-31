from datetime import datetime, timezone

from fastapi import HTTPException
from sqlalchemy import or_, select
from sqlalchemy.orm import Session

from app.audit_service import add_audit_event
from app.models import Permission, Role, RolePermission, User, UserRole, utc_now


def active_role_slugs(db: Session, user: User) -> set[str]:
    now = utc_now()
    rows = db.scalars(
        select(Role.slug)
        .join(UserRole, UserRole.role_id == Role.id)
        .where(
            UserRole.user_id == user.id,
            UserRole.revoked_at.is_(None),
            or_(UserRole.expires_at.is_(None), UserRole.expires_at > now),
            Role.is_active.is_(True),
        )
    ).all()
    # The legacy primary-role column remains a compatibility source only
    # when that exact role has no normalized assignment. A revoked/expired
    # assignment must not be re-enabled by the legacy column.
    roles = set(rows)
    primary_assignment = None
    if user.role:
        primary_assignment = db.scalar(
            select(UserRole)
            .join(Role, Role.id == UserRole.role_id)
            .where(UserRole.user_id == user.id, Role.slug == user.role)
            .limit(1)
        )
        if primary_assignment is None:
            roles.add(user.role)
    return roles


def active_permission_slugs(db: Session, user: User) -> set[str]:
    role_slugs = active_role_slugs(db, user)
    if not role_slugs:
        return set()
    rows = db.scalars(
        select(Permission.slug)
        .join(RolePermission, RolePermission.permission_id == Permission.id)
        .join(Role, Role.id == RolePermission.role_id)
        .where(
            Role.slug.in_(role_slugs),
            Role.is_active.is_(True),
        )
    ).all()
    return set(rows)


def assign_user_roles(
    db: Session,
    *,
    target: User,
    role_slugs: list[str],
    actor: User,
    primary_role: str | None = None,
    expires_at: datetime | None = None,
) -> list[str]:
    normalized = list(dict.fromkeys(role_slugs))
    if not normalized:
        normalized = ["reader"]
    roles = db.scalars(
        select(Role).where(
            Role.slug.in_(normalized),
            Role.is_active.is_(True),
        )
    ).all()
    role_by_slug = {role.slug: role for role in roles}
    missing = [slug for slug in normalized if slug not in role_by_slug]
    if missing:
        raise HTTPException(
            status_code=422,
            detail="Unknown or inactive roles: " + ", ".join(missing),
        )
    if primary_role is None:
        primary_role = normalized[0]
    if primary_role not in role_by_slug:
        raise HTTPException(status_code=422, detail="Primary role must be included in the assigned role list")

    existing = db.scalars(
        select(UserRole)
        .where(UserRole.user_id == target.id)
        .with_for_update()
    ).all()
    existing_by_role = {
        row.role_id: row
        for row in existing
    }
    now = utc_now()
    wanted_ids = {role_by_slug[slug].id for slug in normalized}

    for row in existing:
        if row.role_id not in wanted_ids and row.revoked_at is None:
            row.revoked_at = now

    for slug in normalized:
        role = role_by_slug[slug]
        row = existing_by_role.get(role.id)
        if row is None:
            db.add(
                UserRole(
                    user_id=target.id,
                    role_id=role.id,
                    granted_by_user_id=actor.id,
                    expires_at=expires_at,
                )
            )
        else:
            row.revoked_at = None
            row.granted_by_user_id = actor.id
            row.expires_at = expires_at

    previous_primary = target.role
    target.role = primary_role
    add_audit_event(
        db,
        action="identity.rbac_roles_assigned",
        resource_type="user",
        resource_id=target.id,
        actor_user_id=actor.id,
        metadata={
            "previous_primary_role": previous_primary,
            "primary_role": primary_role,
            "roles": sorted(normalized),
            "expires_at": expires_at.isoformat() if expires_at else None,
        },
    )
    db.commit()
    db.refresh(target)
    return sorted(normalized)


def get_role_catalog(db: Session) -> list[dict]:
    roles = db.scalars(
        select(Role)
        .where(Role.is_active.is_(True))
        .order_by(Role.slug)
    ).all()
    catalog: list[dict] = []
    for role in roles:
        permissions = db.scalars(
            select(Permission.slug)
            .join(RolePermission, RolePermission.permission_id == Permission.id)
            .where(RolePermission.role_id == role.id)
            .order_by(Permission.slug)
        ).all()
        catalog.append({
            "id": role.id,
            "slug": role.slug,
            "display_name": role.display_name,
            "description": role.description,
            "is_system": role.is_system,
            "permissions": permissions,
        })
    return catalog


def get_user_role_assignments(db: Session, target: User) -> list[dict]:
    now = utc_now()
    rows = db.execute(
        select(UserRole, Role)
        .join(Role, Role.id == UserRole.role_id)
        .where(UserRole.user_id == target.id)
        .order_by(Role.slug)
    ).all()
    assignments = []
    for user_role, role in rows:
        expires_at = user_role.expires_at
        if expires_at is not None and expires_at.tzinfo is None:
            expires_at = expires_at.replace(tzinfo=timezone.utc)
        revoked_at = user_role.revoked_at
        if revoked_at is not None and revoked_at.tzinfo is None:
            revoked_at = revoked_at.replace(tzinfo=timezone.utc)
        created_at = user_role.created_at
        if created_at is not None and created_at.tzinfo is None:
            created_at = created_at.replace(tzinfo=timezone.utc)
        assignments.append(
            {
                "id": user_role.id,
                "role_slug": role.slug,
                "display_name": role.display_name,
                "is_active": (
                    revoked_at is None
                    and (expires_at is None or expires_at > now)
                    and role.is_active
                ),
                "granted_by_user_id": user_role.granted_by_user_id,
                "created_at": created_at,
                "expires_at": expires_at,
                "revoked_at": revoked_at,
            }
        )
    return assignments
