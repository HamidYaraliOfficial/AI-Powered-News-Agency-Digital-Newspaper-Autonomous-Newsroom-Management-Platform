"""Interactive bootstrap command for the first newsroom administrator."""

from getpass import getpass
import sys

from pydantic import EmailStr, TypeAdapter, ValidationError
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.database import SessionLocal
from app.audit_service import add_audit_event
from app.models import Role, User, UserRole
from app.security import hash_password


_email_adapter = TypeAdapter(EmailStr)


def create_initial_super_admin(db: Session, email: str, password: str) -> User:
    if not 12 <= len(password) <= 128:
        raise ValueError("Password must contain between 12 and 128 characters.")

    try:
        normalized_email = str(_email_adapter.validate_python(email)).strip().lower()
    except ValidationError as exc:
        raise ValueError("A valid email address is required.") from exc

    existing = db.scalar(select(User).where(User.email == normalized_email))
    if existing is not None:
        raise ValueError("An account with this email already exists.")

    user = User(
        email=normalized_email,
        password_hash=hash_password(password),
        role="super_admin",
        is_active=True,
        email_verified=True,
    )
    db.add(user)
    db.flush()
    super_admin_role = db.scalar(select(Role).where(Role.slug == "super_admin", Role.is_active.is_(True)))
    if super_admin_role is None:
        raise RuntimeError("The RBAC role catalog is not initialized. Run database migrations first.")
    db.add(UserRole(user_id=user.id, role_id=super_admin_role.id))
    add_audit_event(
        db,
        action="identity.initial_super_admin_created",
        resource_type="user",
        resource_id=user.id,
        actor_type="system",
        metadata={"role": "super_admin", "email_verified": True},
    )
    db.commit()
    db.refresh(user)
    return user


def main() -> int:
    email = input("Initial administrator email: ").strip()
    password = getpass("Password (12-128 characters): ")
    confirmation = getpass("Confirm password: ")
    if password != confirmation:
        print("Passwords do not match.", file=sys.stderr)
        return 2

    db = SessionLocal()
    try:
        user = create_initial_super_admin(db, email, password)
        print(f"Created initial super administrator: {user.email}")
        return 0
    except ValueError as exc:
        db.rollback()
        print(str(exc), file=sys.stderr)
        return 2
    finally:
        db.close()


if __name__ == "__main__":
    raise SystemExit(main())
