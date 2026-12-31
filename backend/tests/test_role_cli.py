import pytest
from sqlalchemy import create_engine
from sqlalchemy.orm import Session

from app.models import Base, User
from app.role_cli import assign_staff_role
from app.security import hash_password


def test_local_role_assignment_updates_existing_users_only():
    engine = create_engine("sqlite://")
    Base.metadata.create_all(bind=engine)
    try:
        with Session(engine) as db:
            reporter = User(
                email="reporter@example.com",
                password_hash=hash_password("a-very-long-password"),
                role="reader",
            )
            root = User(
                email="root@example.com",
                password_hash=hash_password("another-long-password"),
                role="super_admin",
            )
            db.add_all([reporter, root])
            db.commit()

            updated = assign_staff_role(db, "REPORTER@example.com", "reporter")
            assert updated.role == "reporter"

            with pytest.raises(ValueError, match="super_admin role cannot be changed"):
                assign_staff_role(db, "root@example.com", "reader")

            with pytest.raises(ValueError, match="Role must be one of"):
                assign_staff_role(db, "reporter@example.com", "super_admin")

            with pytest.raises(ValueError, match="must register first"):
                assign_staff_role(db, "missing@example.com", "reporter")
    finally:
        Base.metadata.drop_all(bind=engine)
        engine.dispose()
