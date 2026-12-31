"""Development bootstrap only.

Production schema changes must use versioned Alembic migrations.
"""
from app.database import engine
from app.models import Base


if __name__ == "__main__":
    Base.metadata.create_all(bind=engine)
    print("Development database tables created.")
