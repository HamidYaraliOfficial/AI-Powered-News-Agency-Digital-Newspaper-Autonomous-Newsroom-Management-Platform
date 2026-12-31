"""Internal worker for the durable AI newsroom task queue.

Run with: PYTHONPATH=backend python -m app.ai_worker
Only the API and this worker should access the queue database.
"""

import asyncio
import logging
import time
from uuid import uuid4

from fastapi import Request
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.ai_tasks import execute_ai_agent_task
from app.ai_workflows import advance_ai_workflows
from app.config import settings
from app.database import SessionLocal
from app.models import AIAgentRun, AIAgentTask, AIGatewayPolicy, AIUsageRecord, User, utc_now
from app.audit_service import add_audit_event


logger = logging.getLogger("newsroom.ai_worker")


def _internal_request() -> Request:
    scope = {
        "type": "http",
        "asgi": {"version": "3.0", "spec_version": "2.3"},
        "http_version": "1.1",
        "method": "POST",
        "scheme": "http",
        "path": "/internal/ai-worker",
        "raw_path": b"/internal/ai-worker",
        "query_string": b"",
        "headers": [],
        "client": ("127.0.0.1", 0),
        "server": ("127.0.0.1", 8000),
    }
    request = Request(scope)
    request.state.request_id = str(uuid4())
    return request


def _fail_expired_lease(db: Session) -> bool:
    now = utc_now()
    task = db.scalar(
        select(AIAgentTask)
        .where(
            AIAgentTask.status == "running",
            AIAgentTask.lease_expires_at.is_not(None),
            AIAgentTask.lease_expires_at <= now,
        )
        .order_by(AIAgentTask.lease_expires_at.asc())
        .with_for_update(skip_locked=True)
        .limit(1)
    )
    if task is None:
        return False

    task.status = "failed"
    task.lease_expires_at = None
    task.error_code = "worker_lease_expired"
    task.completed_at = now
    task.updated_at = now

    reserved_usages = db.scalars(
        select(AIUsageRecord).where(
            AIUsageRecord.request_id == task.correlation_id,
            AIUsageRecord.status == "reserved",
        )
    ).all()
    for usage in reserved_usages:
        usage.status = "failed"
        usage.error_code = "worker_lease_expired"

    running_attempts = db.scalars(
        select(AIAgentRun).where(
            AIAgentRun.task_id == task.id,
            AIAgentRun.status == "running",
        )
    ).all()
    for attempt in running_attempts:
        attempt.status = "failed"
        attempt.error_code = "worker_lease_expired"
        attempt.completed_at = now

    add_audit_event(
        db,
        action="ai.worker_lease_expired",
        resource_type="ai_agent_task",
        resource_id=task.id,
        actor_type="system",
        outcome="failure",
        metadata={
            "task_type": task.task_type,
            "attempts": task.attempts,
            "error_code": "worker_lease_expired",
        },
    )
    db.commit()
    logger.warning("AI task lease expired; task=%s attempts=%s", task.id, task.attempts)
    return True


def run_one_task(session_factory=SessionLocal) -> bool:
    """Claim and execute at most one queued task; return whether work was processed."""
    with session_factory() as db:
        policy = db.get(AIGatewayPolicy, "default")
        if policy is not None and policy.emergency_kill_switch:
            return False
        if _fail_expired_lease(db):
            return True

        task = db.scalar(
            select(AIAgentTask)
            .where(AIAgentTask.status == "queued")
            .order_by(AIAgentTask.created_at.asc())
            .with_for_update(skip_locked=True)
            .limit(1)
        )
        if task is None:
            return False

        user = db.get(User, task.requested_by_user_id)
        if user is None or not user.is_active:
            now = utc_now()
            task.status = "failed"
            task.error_code = "requesting_account_unavailable"
            task.completed_at = now
            task.updated_at = now
            add_audit_event(
                db,
                action="ai.worker_task_rejected",
                resource_type="ai_agent_task",
                resource_id=task.id,
                actor_type="system",
                outcome="denied",
                metadata={"error_code": "requesting_account_unavailable"},
            )
            db.commit()
            return True

        task_id = task.id
        try:
            result = asyncio.run(
                execute_ai_agent_task(
                    task_id,
                    _internal_request(),
                    db,
                    user,
                )
            )
            logger.info(
                "AI task processed; task=%s status=%s attempts=%s",
                task_id,
                result.status,
                result.attempts,
            )
        except Exception:
            db.rollback()
            current = db.scalar(
                select(AIAgentTask)
                .where(AIAgentTask.id == task_id)
                .with_for_update()
            )
            if current is not None and current.status in {"queued", "running"}:
                now = utc_now()
                current.status = "failed"
                current.lease_expires_at = None
                current.error_code = "worker_internal_error"
                current.completed_at = now
                current.updated_at = now
                add_audit_event(
                    db,
                    action="ai.worker_task_failed",
                    resource_type="ai_agent_task",
                    resource_id=current.id,
                    actor_type="system",
                    outcome="failure",
                    metadata={"error_code": "worker_internal_error"},
                )
                db.commit()
            logger.exception("AI worker task failed; task=%s", task_id)
        return True


def main() -> None:
    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s %(levelname)s %(name)s %(message)s",
    )
    logger.info("AI newsroom worker started")
    set_worker_heartbeat("ai-worker", "starting")
    while True:
        try:
            # Coordinator syncs task completion/review state and idempotently queues only DAG-ready nodes.
            coordinated = advance_ai_workflows()
            processed = run_one_task()
            advance_ai_workflows()
            set_worker_heartbeat("ai-worker", "busy" if processed or coordinated else "idle")
        except Exception:
            logger.exception("AI worker poll failed")
            set_worker_heartbeat("ai-worker", "error")
            processed = False
        if not processed:
            time.sleep(settings.ai_worker_poll_seconds)


if __name__ == "__main__":
    main()
