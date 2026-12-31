from decimal import Decimal

from fastapi.testclient import TestClient
from sqlalchemy import create_engine, select
from sqlalchemy.orm import Session, sessionmaker
from sqlalchemy.pool import StaticPool

from app.ai_security import decrypt_provider_credential, encrypt_provider_credential, validate_provider_url
from app.config import settings
from app.database import get_db
from app.main import app
from app.models import AIModel, AIProvider, AIUsageRecord, AIGatewayPolicy, Base, User


TEST_FERNET_KEY = "MDAwMDAwMDAwMDAwMDAwMDAwMDAwMDAwMDAwMDAwMDA="


def setup_client():
    engine = create_engine(
        "sqlite://",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    TestingSessionLocal = sessionmaker(bind=engine, autoflush=False, autocommit=False)
    Base.metadata.create_all(bind=engine)

    def override_get_db():
        db = TestingSessionLocal()
        try:
            yield db
        finally:
            db.close()

    app.dependency_overrides[get_db] = override_get_db
    return TestClient(app), engine, TestingSessionLocal


def create_user(client, session_factory, email, password, role):
    created = client.post(
        "/api/auth/register",
        json={"email": email, "password": password},
    )
    assert created.status_code == 201
    with session_factory() as db:
        user = db.scalar(select(User).where(User.email == email))
        assert user is not None
        user.role = role
        db.commit()
    login = client.post(
        "/api/auth/login",
        json={"email": email, "password": password},
    )
    assert login.status_code == 200
    return {"Authorization": f"Bearer {login.json()['access_token']}"}


def provider_payload(slug="test-groq", **overrides):
    payload = {
        "slug": slug,
        "display_name": "Test Groq-compatible provider",
        "provider_type": "openai_compatible",
        "base_url": "https://api.groq.com/openai/v1",
        "api_key": "test-provider-key-123456789",
        "enabled": True,
    }
    payload.update(overrides)
    return payload


def test_ai_provider_secret_is_encrypted_and_never_returned(monkeypatch):
    client, engine, _ = setup_client()
    monkeypatch.setattr(settings, "ai_provider_encryption_key", TEST_FERNET_KEY)
    try:
        admin = create_user(
            client, session_factory_from_engine(engine),
            "ai-admin@example.com", "a-very-long-ai-admin-password", "super_admin"
        )
        created = client.post("/api/ai/admin/providers", headers=admin, json=provider_payload())
        assert created.status_code == 201
        result = created.json()
        assert result["has_credential"] is True
        assert "api_key" not in result
        assert "credential_ciphertext" not in result

        with Session(engine) as db:
            provider = db.scalar(select(AIProvider).where(AIProvider.slug == "test-groq"))
            assert provider is not None
            assert provider.credential_ciphertext is not None
            assert "test-provider-key" not in provider.credential_ciphertext
            assert decrypt_provider_credential(provider.credential_ciphertext) == "test-provider-key-123456789"

        listed = client.get("/api/ai/admin/providers", headers=admin)
        assert listed.status_code == 200
        assert listed.json()[0]["has_credential"] is True
        assert "credential_ciphertext" not in listed.text
    finally:
        app.dependency_overrides.clear()
        Base.metadata.drop_all(bind=engine)
        engine.dispose()


def session_factory_from_engine(engine):
    return sessionmaker(bind=engine, autoflush=False, autocommit=False)


def test_ai_provider_endpoints_require_super_admin(monkeypatch):
    client, engine, factory = setup_client()
    monkeypatch.setattr(settings, "ai_provider_encryption_key", TEST_FERNET_KEY)
    try:
        reporter = create_user(
            client, factory,
            "ai-reporter@example.com", "a-very-long-ai-reporter-password", "reporter"
        )
        denied = client.post(
            "/api/ai/admin/providers",
            headers=reporter,
            json=provider_payload("unauthorized-provider"),
        )
        assert denied.status_code == 403
        assert client.get("/api/ai/admin/models", headers=reporter).status_code == 403
        assert client.get("/api/ai/admin/policy", headers=reporter).status_code == 403
    finally:
        app.dependency_overrides.clear()
        Base.metadata.drop_all(bind=engine)
        engine.dispose()


def test_ai_gateway_default_policy_is_off_and_free_only(monkeypatch):
    client, engine, factory = setup_client()
    monkeypatch.setattr(settings, "ai_provider_encryption_key", TEST_FERNET_KEY)
    try:
        admin = create_user(
            client, factory,
            "ai-policy-admin@example.com", "a-very-long-ai-policy-admin-password", "super_admin"
        )
        initial = client.get("/api/ai/admin/policy", headers=admin)
        assert initial.status_code == 200
        assert initial.json()["ai_enabled"] is False
        assert initial.json()["autonomy_level"] == 0
        assert initial.json()["allow_paid_models"] is False

        provider = client.post(
            "/api/ai/admin/providers",
            headers=admin,
            json=provider_payload("policy-provider"),
        )
        provider_id = provider.json()["id"]

        paid_model = client.post(
            "/api/ai/admin/models",
            headers=admin,
            json={
                "provider_id": provider_id,
                "model_key": "premium-model",
                "display_name": "Premium Model",
                "max_context_tokens": 32000,
                "capabilities": ["text", "reasoning"],
                "supported_tasks": ["draft"],
                "billing_tier": "paid",
                "license_name": "Provider commercial terms",
                "commercial_use_allowed": True,
                "input_cost_per_million": 2.0,
                "output_cost_per_million": 8.0,
                "enabled": True,
            },
        )
        assert paid_model.status_code == 201
        paid_id = paid_model.json()["id"]

        blocked_policy = client.patch(
            "/api/ai/admin/policy",
            headers=admin,
            json={
                "ai_enabled": True,
                "autonomy_level": 1,
                "allow_paid_models": False,
                "default_model_id": paid_id,
            },
        )
        assert blocked_policy.status_code == 422

        free_model = client.post(
            "/api/ai/admin/models",
            headers=admin,
            json={
                "provider_id": provider_id,
                "model_key": "free-model",
                "display_name": "Free Model",
                "max_context_tokens": 16000,
                "capabilities": ["text"],
                "supported_tasks": ["draft", "summarize"],
                "billing_tier": "free",
                "license_name": "Confirmed test license",
                "commercial_use_allowed": True,
                "enabled": True,
            },
        )
        assert free_model.status_code == 201
        free_id = free_model.json()["id"]

        updated = client.patch(
            "/api/ai/admin/policy",
            headers=admin,
            json={
                "ai_enabled": True,
                "autonomy_level": 1,
                "allow_paid_models": False,
                "daily_request_limit": 40,
                "daily_token_limit": 200000,
                "monthly_budget_usd": 0,
                "max_output_tokens": 2048,
                "default_model_id": free_id,
                "fallback_model_id": None,
                "task_routes": {"draft": free_id, "summarize": free_id},
            },
        )
        assert updated.status_code == 200
        resolved = client.get(
            "/api/ai/admin/resolve-model?task_type=draft",
            headers=admin,
        )
        assert resolved.status_code == 200
        assert resolved.json()["model_id"] == free_id
        assert resolved.json()["billing_tier"] == "free"
        assert resolved.json()["execution_allowed"] is True

        # A paid model cannot be used while the global paid-model switch is off.
        route_paid = client.patch(
            "/api/ai/admin/policy",
            headers=admin,
            json={
                **updated.json(),
                "default_model_id": paid_id,
                "task_routes": {},
            },
        )
        assert route_paid.status_code == 422
    finally:
        app.dependency_overrides.clear()
        Base.metadata.drop_all(bind=engine)
        engine.dispose()


def test_ai_provider_endpoint_validation_blocks_arbitrary_hosts():
    assert validate_provider_url(
        "openai_compatible",
        "https://api.groq.com/openai/v1",
    ) == "https://api.groq.com/openai/v1"
    assert validate_provider_url(
        "anthropic",
        None,
    ) == "https://api.anthropic.com/v1"
    assert validate_provider_url(
        "ollama",
        "http://127.0.0.1:11434",
    ) == "http://127.0.0.1:11434"

    for provider_type, url in [
        ("openai_compatible", "http://api.groq.com/v1"),
        ("openai_compatible", "https://attacker.example.com/v1"),
        ("anthropic", "https://api.openai.com/v1"),
        ("ollama", "http://169.254.169.254/latest/meta-data"),
        ("ollama", "https://localhost:11434"),
        ("ollama", "http://192.168.1.5:11434"),
    ]:
        try:
            validate_provider_url(provider_type, url)
        except ValueError:
            pass
        else:
            raise AssertionError(f"Untrusted provider URL was accepted: {provider_type} {url}")


def test_provider_creation_requires_api_key_for_cloud_and_allows_local_ollama(monkeypatch):
    client, engine, factory = setup_client()
    monkeypatch.setattr(settings, "ai_provider_encryption_key", TEST_FERNET_KEY)
    try:
        admin = create_user(
            client, factory,
            "ai-ollama-admin@example.com", "a-very-long-ai-ollama-admin-password", "super_admin"
        )
        no_key = client.post(
            "/api/ai/admin/providers",
            headers=admin,
            json=provider_payload("no-key-provider", api_key=None),
        )
        assert no_key.status_code == 422

        ollama = client.post(
            "/api/ai/admin/providers",
            headers=admin,
            json={
                "slug": "local-ollama",
                "display_name": "Local Ollama",
                "provider_type": "ollama",
                "base_url": "http://host.docker.internal:11434",
                "enabled": True,
            },
        )
        assert ollama.status_code == 201
        assert ollama.json()["has_credential"] is False
    finally:
        app.dependency_overrides.clear()
        Base.metadata.drop_all(bind=engine)
        engine.dispose()


def test_ai_usage_summary_does_not_expose_prompt_or_response_payloads(monkeypatch):
    client, engine, factory = setup_client()
    monkeypatch.setattr(settings, "ai_provider_encryption_key", TEST_FERNET_KEY)
    try:
        admin = create_user(
            client, factory,
            "ai-usage-admin@example.com", "a-very-long-ai-usage-admin-password", "super_admin"
        )
        with factory() as db:
            db.add(
                AIUsageRecord(
                    id="ai-usage-test",
                    request_id="request-test",
                    task_type="draft",
                    status="succeeded",
                    input_tokens=100,
                    output_tokens=50,
                    estimated_cost_usd=Decimal("0.000000"),
                    latency_ms=80,
                    error_code=None,
                )
            )
            db.commit()
        response = client.get("/api/ai/admin/usage", headers=admin)
        assert response.status_code == 200
        assert response.json()["requests_today"] == 1
        assert response.json()["successful_today"] == 1
        assert response.json()["input_tokens_today"] == 100
        assert response.json()["output_tokens_today"] == 50
        assert "prompt" not in response.text.lower()
        assert "response_payload" not in response.text.lower()
    finally:
        app.dependency_overrides.clear()
        Base.metadata.drop_all(bind=engine)
        engine.dispose()
