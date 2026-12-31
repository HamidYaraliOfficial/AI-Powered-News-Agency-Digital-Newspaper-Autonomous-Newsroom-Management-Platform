"""Interactive local command for assigning a newsroom role to an existing account."""

from getpass import getpass
import sys

from pydantic import EmailStr, TypeAdapter, ValidationError
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.database import SessionLocal
from app.audit_service import add_audit_event
from app.models import Role, User, UserRole, utc_now


_email_adapter = TypeAdapter(EmailStr)
ASSIGNABLE_ROLES = {"reader", "reporter", "section_editor", "editor_in_chief", "fact_checker", "legal_reviewer"}


def assign_staff_role(db: Session, email: str, role: str) -> User:
    if role not in ASSIGNABLE_ROLES:
        raise ValueError("Role must be one of: " + ", ".join(sorted(ASSIGNABLE_ROLES)))

    try:
        normalized_email = str(_email_adapter.validate_python(email)).strip().lower()
    except ValidationError as exc:
        raise ValueError("A valid email address is required.") from exc

    user = db.scalar(select(User).where(User.email == normalized_email))
    if user is None:
        raise ValueError("No account exists for this email. The user must register first.")
    if user.role == "super_admin":
        raise ValueError("The super_admin role cannot be changed by this command.")

    role_record = db.scalar(
        select(Role).where(Role.slug == role, Role.is_active.is_(True))
    )
    if role_record is None:
        raise ValueError("The RBAC role catalog is not initialized. Run database migrations first.")

    previous_role = user.role
    assignments = db.scalars(
        select(UserRole).where(UserRole.user_id == user.id).with_for_update()
    ).all()
    matching = None
    for assignment in assignments:
        if assignment.role_id == role_record.id:
            matching = assignment
            assignment.revoked_at = None
        elif assignment.revoked_at is None:
            assignment.revoked_at = utc_now()
    if matching is None:
        db.add(UserRole(user_id=user.id, role_id=role_record.id))
    user.role = role
    add_audit_event(
        db,
        action="identity.staff_role_assigned",
        resource_type="user",
        resource_id=user.id,
        actor_type="system",
        metadata={"previous_role": previous_role, "new_role": role, "role_id": role_record.id},
    )
    db.commit()
    db.refresh(user)
    return user


def main() -> int:
    email = input("Existing account email: ").strip()
    print("Available roles: reader, reporter, section_editor, editor_in_chief, fact_checker, legal_reviewer")
    role = input("New role: ").strip()
    confirmation = input("Type APPLY to confirm: ").strip()
    if confirmation != "APPLY":
        print("No changes made.")
        return 2

    db = SessionLocal()
    try:
        user = assign_staff_role(db, email, role)
        print(f"Updated {user.email} to role {user.role}")
        return 0
    except ValueError as exc:
        db.rollback()
        print(str(exc), file=sys.stderr)
        return 2
    finally:
        db.close()


if __name__ == "__main__":
    raise SystemExit(main())
