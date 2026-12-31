from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from app.database import get_db
from app.dependencies import require_roles
from app.models import User
from app.worker_status import get_worker_heartbeats


router = APIRouter(prefix="/api/admin/operations", tags=["operations"])


@router.get("/workers")
def read_worker_status(
    db: Session = Depends(get_db),
    user: User = Depends(require_roles("super_admin")),
) -> dict:
    # The DB dependency makes the operational endpoint share the API request
    # lifecycle; the heartbeat itself is stored in Redis with a short TTL.
    return get_worker_heartbeats()
