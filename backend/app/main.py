from fastapi import Depends, FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from sqlalchemy import text
from sqlalchemy.orm import Session

from app.auth import router as auth_router
from app.staff_invitations import router as staff_invitations_router
from app.assignments import router as assignments_router
from app.audit import router as audit_router
from app.ai_gateway import router as ai_gateway_router
from app.ai_tasks import router as ai_tasks_router
from app.ai_workflows import router as ai_workflows_router
from app.homepage import router as homepage_router
from app.breaking_news import router as breaking_news_router
from app.reporters import router as reporters_router
from app.reader_feedback import router as reader_feedback_router
from app.staff_messages import router as staff_messages_router
from app.newsletter_campaigns import router as newsletter_campaigns_router
from app.media_rights import router as media_rights_router
from app.news import router as news_router
from app.comments import router as comments_router
from app.newsletter import router as newsletter_router
from app.notifications import router as notifications_router
from app.saved_news import router as saved_news_router
from app.operations import router as operations_router
from app.performance import router as performance_router
from app.tips import router as tips_router
from app.config import settings
from app.database import get_db
from app.middleware import RequestBodySizeLimitMiddleware


app = FastAPI(
    title="Newsroom Platform API",
    version="0.1.0",
    description="API foundation for the digital newspaper and newsroom platform.",
)

app.add_middleware(RequestBodySizeLimitMiddleware, max_body_bytes=settings.media_upload_max_bytes + 1024 * 1024)

app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.allowed_origins,
    allow_credentials=True,
    allow_methods=["GET", "POST", "PUT", "PATCH", "DELETE", "OPTIONS"],
    allow_headers=["Authorization", "Content-Type", "X-CSRF-Token"],
    expose_headers=["X-Request-ID"],
)

app.include_router(auth_router)
app.include_router(staff_invitations_router)
app.include_router(audit_router)
app.include_router(ai_gateway_router)
app.include_router(ai_tasks_router)
app.include_router(ai_workflows_router)
app.include_router(news_router)
app.include_router(comments_router)
app.include_router(reporters_router)
app.include_router(reader_feedback_router)
app.include_router(staff_messages_router)
app.include_router(newsletter_campaigns_router)
app.include_router(media_rights_router)
app.include_router(breaking_news_router)
app.include_router(homepage_router)
app.include_router(assignments_router)
app.include_router(saved_news_router)
app.include_router(newsletter_router)
app.include_router(notifications_router)
app.include_router(tips_router)


@app.get("/health/live", tags=["health"])
def liveness() -> dict[str, str]:
    return {"status": "ok"}


@app.get("/health/ready", tags=["health"])
def readiness(db: Session = Depends(get_db)) -> dict[str, str]:
    db.execute(text("SELECT 1"))
    redis_status = "not_configured"
    if settings.app_env == "production" or settings.redis_url:
        from app.rate_limit import get_redis_client
        from redis.exceptions import RedisError

        client = get_redis_client()
        if client is None:
            raise HTTPException(status_code=503, detail="Redis is required but not configured")
        try:
            client.ping()
            redis_status = "ok"
        except RedisError as exc:
            raise HTTPException(status_code=503, detail="Redis readiness check failed") from exc
    return {"status": "ready", "database": "ok", "redis": redis_status}



from uuid import uuid4


@app.middleware("http")
async def request_id_middleware(request, call_next):
    request_id = str(uuid4())
    request.state.request_id = request_id
    response = await call_next(request)
    response.headers["X-Request-ID"] = request_id
    return response


from app.rbac import router as rbac_router
app.include_router(rbac_router)
app.include_router(operations_router)
app.include_router(performance_router)
