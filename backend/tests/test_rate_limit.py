from fastapi import HTTPException, Request
from redis.exceptions import ConnectionError as RedisConnectionError
import pytest

from app.config import settings
from app.rate_limit import enforce_rate_limit, reset_local_rate_limits


def build_request(host="203.0.113.10"):
    return Request(
        {
            "type": "http",
            "http_version": "1.1",
            "method": "POST",
            "scheme": "http",
            "path": "/api/tips",
            "raw_path": b"/api/tips",
            "query_string": b"",
            "headers": [],
            "client": (host, 54321),
            "server": ("testserver", 8000),
        }
    )


def test_local_rate_limit_blocks_after_configured_threshold(monkeypatch):
    reset_local_rate_limits()
    monkeypatch.setattr(settings, "redis_url", None)
    monkeypatch.setattr(settings, "app_env", "test")
    request = build_request()

    enforce_rate_limit(request, "unit-test", limit=2, window_seconds=60)
    enforce_rate_limit(request, "unit-test", limit=2, window_seconds=60)

    with pytest.raises(HTTPException) as error:
        enforce_rate_limit(request, "unit-test", limit=2, window_seconds=60)

    assert error.value.status_code == 429
    assert error.value.headers["Retry-After"] == "60"
    reset_local_rate_limits()


def test_production_fails_closed_when_redis_is_unavailable(monkeypatch):
    class BrokenRedis:
        def eval(self, *args, **kwargs):
            raise RedisConnectionError("test Redis outage")

    monkeypatch.setattr(settings, "app_env", "production")
    monkeypatch.setattr(
        "app.rate_limit.get_redis_client",
        lambda: BrokenRedis(),
    )

    with pytest.raises(HTTPException) as error:
        enforce_rate_limit(build_request("203.0.113.11"), "production-test", limit=5, window_seconds=60)

    assert error.value.status_code == 503
