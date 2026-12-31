import hashlib
import hmac
import threading
import time
from collections import defaultdict

from fastapi import HTTPException, Request, status
from redis import Redis
from redis.exceptions import RedisError

from app.config import settings


_WINDOW_SCRIPT = """
local count = redis.call('INCR', KEYS[1])
if count == 1 then
    redis.call('EXPIRE', KEYS[1], ARGV[1])
end
return count
"""

_client: Redis | None = None
_client_lock = threading.Lock()
_local_lock = threading.Lock()
_local_windows: dict[str, list[float]] = defaultdict(list)


def get_redis_client() -> Redis | None:
    global _client
    if not settings.redis_url:
        return None
    if _client is None:
        with _client_lock:
            if _client is None:
                _client = Redis.from_url(
                    settings.redis_url,
                    decode_responses=True,
                    socket_connect_timeout=1,
                    socket_timeout=1,
                    health_check_interval=30,
                )
    return _client


def _client_fingerprint(request: Request) -> str:
    host = request.client.host if request.client else "unknown"
    return hmac.new(
        settings.jwt_secret_key.encode("utf-8"),
        host.encode("utf-8"),
        hashlib.sha256,
    ).hexdigest()


def _consume_local(key: str, limit: int, window_seconds: int) -> int:
    now = time.monotonic()
    cutoff = now - window_seconds
    with _local_lock:
        hits = [instant for instant in _local_windows[key] if instant > cutoff]
        hits.append(now)
        _local_windows[key] = hits
        return len(hits)


def reset_local_rate_limits() -> None:
    """Clear process-local test/development counters."""
    with _local_lock:
        _local_windows.clear()


def enforce_rate_limit(
    request: Request,
    scope: str,
    *,
    limit: int,
    window_seconds: int,
) -> None:
    fingerprint = _client_fingerprint(request)
    key = f"newsroom:rate:{scope}:{fingerprint}"
    client = get_redis_client()

    try:
        if client is None:
            count = _consume_local(key, limit, window_seconds)
        else:
            count = int(client.eval(_WINDOW_SCRIPT, 1, key, window_seconds))
    except RedisError:
        if settings.app_env == "production":
            raise HTTPException(
                status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
                detail="Rate limiting service is unavailable",
                headers={"Retry-After": str(window_seconds)},
            )
        count = _consume_local(key, limit, window_seconds)

    if count > limit:
        raise HTTPException(
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
            detail="Too many requests. Please retry later.",
            headers={"Retry-After": str(window_seconds)},
        )
