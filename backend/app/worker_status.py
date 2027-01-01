"""Redis-backed liveness heartbeat for independent newsroom workers."""

import json
from datetime import datetime, timezone
from typing import Literal

from redis.exceptions import RedisError

from app.rate_limit import get_redis_client


WorkerName = Literal["ai-worker", "news-publisher", "notification-digest-worker"]
WorkerState = Literal["starting", "idle", "busy", "error"]


HEARTBEAT_TTL_SECONDS = 90
STALE_AFTER_SECONDS = 75
WORKERS: tuple[WorkerName, ...] = ("ai-worker", "news-publisher", "notification-digest-worker")


def set_worker_heartbeat(worker: WorkerName, state: WorkerState) -> bool:
    client = get_redis_client()
    if client is None:
        return False

    payload = {
        "worker": worker,
        "state": state,
        "last_seen_at": datetime.now(timezone.utc).isoformat(),
    }
    try:
        client.setex(
            f"newsroom:worker:{worker}",
            HEARTBEAT_TTL_SECONDS,
            json.dumps(payload, separators=(",", ":")),
        )
        return True
    except RedisError:
        return False


def get_worker_heartbeats() -> dict:
    client = get_redis_client()
    now = datetime.now(timezone.utc)
    if client is None:
        return {
            "redis_available": False,
            "checked_at": now.isoformat(),
            "workers": [
                {
                    "worker": name,
                    "status": "unavailable",
                    "last_seen_at": None,
                    "age_seconds": None,
                }
                for name in WORKERS
            ],
        }

    try:
        client.ping()
        results = []
        for name in WORKERS:
            raw = client.get(f"newsroom:worker:{name}")
            if raw is None:
                results.append({
                    "worker": name,
                    "status": "unknown",
                    "last_seen_at": None,
                    "age_seconds": None,
                })
                continue
            payload = json.loads(raw)
            last_seen = datetime.fromisoformat(payload["last_seen_at"])
            if last_seen.tzinfo is None:
                last_seen = last_seen.replace(tzinfo=timezone.utc)
            age = max(0, int((now - last_seen).total_seconds()))
            state = payload.get("state", "unknown")
            status = "stale" if age > STALE_AFTER_SECONDS else state
            results.append({
                "worker": name,
                "status": status,
                "last_seen_at": last_seen.isoformat(),
                "age_seconds": age,
            })
        return {
            "redis_available": True,
            "checked_at": now.isoformat(),
            "workers": results,
        }
    except (RedisError, ValueError, TypeError, KeyError):
        return {
            "redis_available": False,
            "checked_at": now.isoformat(),
            "workers": [
                {
                    "worker": name,
                    "status": "unavailable",
                    "last_seen_at": None,
                    "age_seconds": None,
                }
                for name in WORKERS
            ],
        }
