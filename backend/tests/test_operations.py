import json
from datetime import datetime, timedelta, timezone

import pytest
from fastapi import HTTPException
from sqlalchemy import create_engine
from sqlalchemy.orm import Session

from app.config import settings
from app.main import readiness
from app.worker_status import get_worker_heartbeats, set_worker_heartbeat


class FakeRedis:
    def __init__(self):
        self.values = {}

    def setex(self, key, ttl, value):
        self.values[key] = value
        self.ttl = ttl

    def get(self, key):
        return self.values.get(key)

    def ping(self):
        return True


def test_worker_heartbeat_reports_idle_and_missing_workers(monkeypatch):
    client = FakeRedis()
    monkeypatch.setattr("app.worker_status.get_redis_client", lambda: client)

    assert set_worker_heartbeat("ai-worker", "idle") is True
    result = get_worker_heartbeats()

    assert result["redis_available"] is True
    rows = {item["worker"]: item for item in result["workers"]}
    assert rows["ai-worker"]["status"] == "idle"
    assert rows["ai-worker"]["age_seconds"] is not None
    assert rows["news-publisher"]["status"] == "unknown"
    assert client.ttl == 90


def test_worker_heartbeat_marks_expired_process_stale(monkeypatch):
    client = FakeRedis()
    old = (datetime.now(timezone.utc) - timedelta(seconds=120)).isoformat()
    client.values["newsroom:worker:news-publisher"] = json.dumps({
        "worker": "news-publisher",
        "state": "idle",
        "last_seen_at": old,
    })
    monkeypatch.setattr("app.worker_status.get_redis_client", lambda: client)

    result = get_worker_heartbeats()
    rows = {item["worker"]: item for item in result["workers"]}
    assert rows["news-publisher"]["status"] == "stale"
    assert rows["news-publisher"]["age_seconds"] >= 120


def test_worker_status_fails_closed_when_redis_is_unavailable(monkeypatch):
    monkeypatch.setattr("app.worker_status.get_redis_client", lambda: None)
    result = get_worker_heartbeats()
    assert result["redis_available"] is False
    assert all(item["status"] == "unavailable" for item in result["workers"])


def test_production_readiness_checks_redis_health(monkeypatch):
    engine = create_engine("sqlite://")
    original_env = settings.app_env
    original_redis = settings.redis_url
    try:
        monkeypatch.setattr(settings, "app_env", "production")
        monkeypatch.setattr(settings, "redis_url", "redis://test/0")
        monkeypatch.setattr("app.rate_limit.get_redis_client", lambda: None)
        with Session(engine) as db:
            with pytest.raises(HTTPException) as missing:
                readiness(db)
            assert missing.value.status_code == 503

        class PingRedis:
            def ping(self):
                return True

        monkeypatch.setattr("app.rate_limit.get_redis_client", lambda: PingRedis())
        with Session(engine) as db:
            response = readiness(db)
        assert response == {"status": "ready", "database": "ok", "redis": "ok"}
    finally:
        monkeypatch.setattr(settings, "app_env", original_env)
        monkeypatch.setattr(settings, "redis_url", original_redis)
        engine.dispose()


def test_notification_digest_worker_is_included_in_operational_heartbeats(monkeypatch):
    client = FakeRedis()
    monkeypatch.setattr("app.worker_status.get_redis_client", lambda: client)

    assert set_worker_heartbeat("notification-digest-worker", "idle") is True
    result = get_worker_heartbeats()
    rows = {item["worker"]: item for item in result["workers"]}

    assert "notification-digest-worker" in rows
    assert rows["notification-digest-worker"]["status"] == "idle"
    payload = json.loads(client.get("newsroom:worker:notification-digest-worker"))
    assert payload["worker"] == "notification-digest-worker"
    assert payload["state"] == "idle"
    assert client.ttl == 90
