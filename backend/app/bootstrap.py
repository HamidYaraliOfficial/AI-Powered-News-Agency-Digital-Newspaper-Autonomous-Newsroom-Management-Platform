"""Development bootstrap only.

Production schema changes must use versioned Alembic migrations.
"""
from app.config import settings
from app.database import engine
from app.models import Base


if __name__ == "__main__":
    if settings.app_env == "production":
        raise RuntimeError(
            "Automatic create_all is disabled in production. Apply versioned database migrations."
        )
    Base.metadata.create_all(bind=engine)
    print("Development database tables created.")
