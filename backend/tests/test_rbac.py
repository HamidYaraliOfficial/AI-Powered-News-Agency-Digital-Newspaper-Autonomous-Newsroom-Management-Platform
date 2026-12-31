from datetime import datetime, timedelta, timezone

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, select
from sqlalchemy.orm import Session, sessionmaker
from sqlalchemy.pool import StaticPool

from app.database import get_db
from app.main import app
from app.models import Base, Permission, Role, RolePermission, User, UserRole
from app.rbac_service import active_permission_slugs, active_role_slugs, assign_user_roles
from app.security import hash_password


def setup_database():
    engine = create_engine(
        "sqlite://",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    factory = sessionmaker(bind=engine, autoflush=False, autocommit=False)
    Base.metadata.create_all(bind=engine)
    return engine, factory


def seed_roles(db: Session) -> dict[str, Role]:
    definitions = [
        ("reader", "Reader"),
        ("reporter", "Reporter"),
        ("section_editor", "Section editor"),
        ("editor_in_chief", "Editor in chief"),
        ("super_admin", "Super administrator"),
        ("fact_checker", "Fact checker"),
        ("legal_reviewer", "Legal reviewer"),
    ]
    roles = {}
    for slug, label in definitions:
        role = Role(
            slug=slug,
            display_name=label,
            description=label + " role",
            is_system=True,
            is_active=True,
        )
        db.add(role)
        roles[slug] = role
    db.add_all([
        Permission(
            slug="news.publish",
            resource="news",
            action="publish",
            description="Publish a reviewed story",
        ),
        Permission(
            slug="news.fact_check",
            resource="news",
            action="fact_check",
            description="Record fact-check evidence",
        ),
        Permission(
            slug="users.roles.manage",
            resource="users",
            action="roles_manage",
            description="Manage normalized user role assignments",
        ),
    ])
    db.flush()
    publish = db.scalar(select(Permission).where(Permission.slug == "news.publish"))
    fact = db.scalar(select(Permission).where(Permission.slug == "news.fact_check"))
    manage_roles = db.scalar(select(Permission).where(Permission.slug == "users.roles.manage"))
    db.add(RolePermission(role_id=roles["super_admin"].id, permission_id=manage_roles.id))
    db.add(RolePermission(role_id=roles["editor_in_chief"].id, permission_id=publish.id))
    db.add(RolePermission(role_id=roles["fact_checker"].id, permission_id=fact.id))
    db.add(RolePermission(role_id=roles["super_admin"].id, permission_id=publish.id))
    db.add(RolePermission(role_id=roles["super_admin"].id, permission_id=fact.id))
    db.commit()
    return roles


def make_user(db: Session, email: str, primary_role: str) -> User:
    user = User(
        email=email,
        password_hash=hash_password("rbac-test-password-long-enough"),
        role=primary_role,
        is_active=True,
    )
    db.add(user)
    db.commit()
    db.refresh(user)
    return user


def test_active_roles_and_permissions_include_multiple_roles_and_expiry():
    engine, factory = setup_database()
    try:
        with factory() as db:
            roles = seed_roles(db)
            user = make_user(db, "multi-role@example.com", "reader")
            now = datetime.now(timezone.utc)
            db.add_all([
                UserRole(user_id=user.id, role_id=roles["reader"].id),
                UserRole(user_id=user.id, role_id=roles["fact_checker"].id),
                UserRole(
                    user_id=user.id,
                    role_id=roles["editor_in_chief"].id,
                    expires_at=now - timedelta(seconds=1),
                ),
                UserRole(
                    user_id=user.id,
                    role_id=roles["reporter"].id,
                    revoked_at=now,
                ),
            ])
            db.commit()

            active = active_role_slugs(db, user)
            assert active == {"reader", "fact_checker"}
            assert active_permission_slugs(db, user) == {"news.fact_check"}

            # If the legacy primary role has an expired normalized assignment,
            # it must not be re-enabled by the old string column.
            user.role = "editor_in_chief"
            db.commit()
            active_after_expiry = active_role_slugs(db, user)
            assert "editor_in_chief" not in active_after_expiry
            assert "fact_checker" in active_after_expiry
    finally:
        Base.metadata.drop_all(bind=engine)
        engine.dispose()


def test_legacy_primary_role_remains_compatible_when_no_matching_assignment_exists():
    engine, factory = setup_database()
    try:
        with factory() as db:
            roles = seed_roles(db)
            user = make_user(db, "legacy-role@example.com", "reporter")
            db.add(UserRole(user_id=user.id, role_id=roles["reader"].id))
            db.commit()

            # During migration/testing, changing the legacy primary field is
            # treated as the primary role only when no normalized assignment
            # exists for that exact role.
            user.role = "fact_checker"
            db.commit()
            assert active_role_slugs(db, user) == {"reader", "fact_checker"}
    finally:
        Base.metadata.drop_all(bind=engine)
        engine.dispose()


def test_assign_user_roles_revokes_removed_roles_and_records_grants():
    engine, factory = setup_database()
    try:
        with factory() as db:
            roles = seed_roles(db)
            admin = make_user(db, "rbac-admin@example.com", "super_admin")
            target = make_user(db, "rbac-target@example.com", "reader")
            db.add(UserRole(user_id=admin.id, role_id=roles["super_admin"].id))
            db.add(UserRole(user_id=target.id, role_id=roles["reader"].id))
            db.commit()

            expiry = datetime.now(timezone.utc) + timedelta(days=14)
            assigned = assign_user_roles(
                db,
                target=target,
                role_slugs=["reporter", "fact_checker"],
                actor=admin,
                primary_role="reporter",
                expires_at=expiry,
            )
            assert assigned == ["fact_checker", "reporter"]
            assert target.role == "reporter"
            active = active_role_slugs(db, target)
            assert active == {"reporter", "fact_checker"}
            rows = db.scalars(select(UserRole).where(UserRole.user_id == target.id)).all()
            reader = next(row for row in rows if row.role_id == roles["reader"].id)
            assert reader.revoked_at is not None
            fact = next(row for row in rows if row.role_id == roles["fact_checker"].id)
            assert fact.expires_at is not None
            assert fact.granted_by_user_id == admin.id
    finally:
        Base.metadata.drop_all(bind=engine)
        engine.dispose()


def create_account(client, factory, email: str, role_slug: str, role_id: str | None = None):
    password = "a-very-long-password-for-rbac-tests"
    created = client.post(
        "/api/auth/register",
        json={"email": email, "password": password},
    )
    assert created.status_code == 201
    with factory() as db:
        user = db.scalar(select(User).where(User.email == email))
        assert user is not None
        user.role = role_slug
        if role_id:
            db.add(UserRole(user_id=user.id, role_id=role_id))
        db.commit()
        user_id = user.id
    login = client.post(
        "/api/auth/login",
        json={"email": email, "password": password},
    )
    assert login.status_code == 200
    return {"Authorization": f"Bearer {login.json()['access_token']}"}, user_id


def test_rbac_admin_api_assigns_multiple_roles_and_rejects_last_super_admin_removal():
    engine, factory = setup_database()
    app.dependency_overrides.clear()

    def override_get_db():
        db = factory()
        try:
            yield db
        finally:
            db.close()

    app.dependency_overrides[get_db] = override_get_db
    client = TestClient(app)
    try:
        with factory() as db:
            roles = seed_roles(db)
            role_ids = {slug: role.id for slug, role in roles.items()}

        admin_headers, admin_id = create_account(
            client, factory, "rbac-root@example.com", "super_admin"
        )
        target_headers, target_id = create_account(
            client, factory, "rbac-target-api@example.com", "reader"
        )
        with factory() as db:
            admin = db.get(User, admin_id)
            target = db.get(User, target_id)
            assert admin is not None and target is not None
            db.add(UserRole(user_id=admin.id, role_id=role_ids["super_admin"]))
            # Registration already created the target's normalized reader role.
            db.commit()

        # The reader account has no users.roles.manage permission.
        reader_denied = client.get("/api/admin/rbac/roles", headers=target_headers)
        assert reader_denied.status_code == 403

        role_catalog = client.get("/api/admin/rbac/roles", headers=admin_headers)
        assert role_catalog.status_code == 200
        assert {item["slug"] for item in role_catalog.json()} >= {
            "reader", "reporter", "super_admin", "fact_checker"
        }

        search = client.get(
            "/api/admin/rbac/users?query=rbac-target-api",
            headers=admin_headers,
        )
        assert search.status_code == 200
        assert any(item["id"] == target_id for item in search.json())

        assigned = client.put(
            f"/api/admin/rbac/users/{target_id}/roles",
            headers=admin_headers,
            json={
                "roles": ["reporter", "fact_checker"],
                "primary_role": "reporter",
                "expires_at": (datetime.now(timezone.utc) + timedelta(days=7)).isoformat(),
            },
        )
        assert assigned.status_code == 200, assigned.text
        assert assigned.json()["roles"] == ["fact_checker", "reporter"]

        assignments = client.get(
            f"/api/admin/rbac/users/{target_id}/roles",
            headers=admin_headers,
        )
        assert assignments.status_code == 200
        assert {item["role_slug"] for item in assignments.json() if item["is_active"]} == {
            "reporter", "fact_checker"
        }

        # Create an additional normalized super_admin target and ensure the
        # only active administrator cannot be removed by an administrator.
        # The actor's primary role is still backed by a normalized assignment,
        # so the target cannot be the last one while an actor can authorize.
        bad_expiry = client.put(
            f"/api/admin/rbac/users/{target_id}/roles",
            headers=admin_headers,
            json={
                "roles": ["reporter"],
                "primary_role": "reporter",
                "expires_at": "2030-01-01T00:00:00",
            },
        )
        assert bad_expiry.status_code == 422

        self_demote = client.put(
            f"/api/admin/rbac/users/{admin_id}/roles",
            headers=admin_headers,
            json={"roles": ["reader"], "primary_role": "reader"},
        )
        assert self_demote.status_code == 409
    finally:
        app.dependency_overrides.clear()
        Base.metadata.drop_all(bind=engine)
        engine.dispose()



def test_public_registration_creates_normalized_reader_assignment():
    engine, factory = setup_database()
    app.dependency_overrides.clear()

    def override_get_db():
        db = factory()
        try:
            yield db
        finally:
            db.close()

    app.dependency_overrides[get_db] = override_get_db
    client = TestClient(app)
    try:
        with factory() as db:
            roles = seed_roles(db)
            reader_role_id = roles["reader"].id

        created = client.post(
            "/api/auth/register",
            json={
                "email": "rbac-reader-register@example.com",
                "password": "a-very-long-password-for-rbac-tests",
            },
        )
        assert created.status_code == 201, created.text

        with factory() as db:
            user = db.scalar(
                select(User).where(User.email == "rbac-reader-register@example.com")
            )
            assert user is not None
            assignments = db.scalars(
                select(UserRole).where(UserRole.user_id == user.id)
            ).all()
            assert len(assignments) == 1
            assert assignments[0].role_id == reader_role_id
            assert assignments[0].revoked_at is None
    finally:
        app.dependency_overrides.clear()
        Base.metadata.drop_all(bind=engine)
        engine.dispose()


def test_last_active_super_admin_cannot_be_removed_by_legacy_primary_role_admin():
    engine, factory = setup_database()
    app.dependency_overrides.clear()

    def override_get_db():
        db = factory()
        try:
            yield db
        finally:
            db.close()

    app.dependency_overrides[get_db] = override_get_db
    client = TestClient(app)
    try:
        with factory() as db:
            roles = seed_roles(db)
            super_admin_role_id = roles["super_admin"].id
            # The actor is temporarily represented by the legacy primary field.
            # The only normalized super_admin assignment belongs to the target.
            target = make_user(db, "last-super-admin@example.com", "super_admin")
            target_id = target.id
            db.add(UserRole(user_id=target_id, role_id=super_admin_role_id))
            db.commit()

        actor_headers, actor_id = create_account(
            client,
            factory,
            "legacy-rbac-admin@example.com",
            "super_admin",
        )
        response = client.put(
            f"/api/admin/rbac/users/{target_id}/roles",
            headers=actor_headers,
            json={"roles": ["reader"], "primary_role": "reader"},
        )
        assert response.status_code == 409
        assert "last active super administrator" in response.json()["detail"].lower()
    finally:
        app.dependency_overrides.clear()
        Base.metadata.drop_all(bind=engine)
        engine.dispose()



def test_expired_or_revoked_normalized_super_admin_has_no_legacy_permission_bypass():
    from fastapi import HTTPException

    from app.dependencies import require_permissions, require_roles

    engine, factory = setup_database()
    try:
        with factory() as db:
            roles = seed_roles(db)
            admin = make_user(db, "expired-normalized-admin@example.com", "super_admin")
            db.add(
                UserRole(
                    user_id=admin.id,
                    role_id=roles["super_admin"].id,
                    expires_at=datetime.now(timezone.utc) - timedelta(minutes=1),
                )
            )
            db.commit()

            permission_guard = require_permissions("news.publish")
            role_guard = require_roles("super_admin")

            with pytest.raises(HTTPException) as permission_error:
                permission_guard(admin, db)
            assert permission_error.value.status_code == 403

            with pytest.raises(HTTPException) as role_error:
                role_guard(admin, db)
            assert role_error.value.status_code == 403

            # An active normalized administrator retains only the permissions
            # explicitly assigned by the role catalog, not a bypass in the guard.
            active_admin = make_user(db, "active-normalized-admin@example.com", "super_admin")
            db.add(UserRole(user_id=active_admin.id, role_id=roles["super_admin"].id))
            db.commit()
            assert permission_guard(active_admin, db) is active_admin
            assert role_guard(active_admin, db) is active_admin
    finally:
        Base.metadata.drop_all(bind=engine)
        engine.dispose()



def test_authenticated_user_can_read_own_active_roles_when_admin_is_secondary():
    engine, factory = setup_database()
    app.dependency_overrides.clear()

    def override_get_db():
        db = factory()
        try:
            yield db
        finally:
            db.close()

    app.dependency_overrides[get_db] = override_get_db
    client = TestClient(app)
    try:
        with factory() as db:
            roles = seed_roles(db)
            super_admin_role_id = roles["super_admin"].id

        headers, user_id = create_account(
            client, factory, "secondary-admin@example.com", "reader"
        )
        with factory() as db:
            user = db.get(User, user_id)
            assert user is not None
            assert user.role == "reader"
            db.add(UserRole(user_id=user.id, role_id=super_admin_role_id))
            db.commit()

        response = client.get("/api/auth/me/roles", headers=headers)
        assert response.status_code == 200, response.text
        assert response.json() == ["reader", "super_admin"]

        unauthenticated = client.get("/api/auth/me/roles")
        assert unauthenticated.status_code == 401
    finally:
        app.dependency_overrides.clear()
        Base.metadata.drop_all(bind=engine)
        engine.dispose()
