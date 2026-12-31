import asyncio
import hashlib
import json
import os
from concurrent.futures import ThreadPoolExecutor
from decimal import Decimal
from uuid import uuid4

import pytest
from sqlalchemy import create_engine, select
from sqlalchemy.orm import sessionmaker

from app.ai_adapters import ChatCompletion
from app.ai_security import encrypt_ai_task_data, encrypt_provider_credential
from app.config import settings
from app.models import (
    AIModel,
    AIProvider,
    AIAgentDefinition,
    AIAgentRun,
    AIAgentTask,
    AIGatewayPolicy,
    AIUsageRecord,
    Base,
    User,
    utc_now,
)
from app.ai_worker import run_one_task
from app.security import hash_password


POSTGRES_TEST_URL = os.getenv("POSTGRES_TEST_URL")
FERNET_KEY = "MDAwMDAwMDAwMDAwMDAwMDAwMDAwMDAwMDAwMDAwMDA="


@pytest.mark.skipif(not POSTGRES_TEST_URL, reason="POSTGRES_TEST_URL is not configured in this environment")
def test_postgres_workers_claim_distinct_tasks_with_skip_locked(monkeypatch):
    monkeypatch.setattr(settings, "ai_provider_encryption_key", FERNET_KEY)
    monkeypatch.setattr(settings, "ai_task_encryption_key", FERNET_KEY)
    engine = create_engine(
        POSTGRES_TEST_URL,
        pool_size=8,
        max_overflow=4,
        pool_pre_ping=True,
    )
    TestingSessionLocal = sessionmaker(bind=engine, autoflush=False, autocommit=False)

    Base.metadata.drop_all(bind=engine)
    Base.metadata.create_all(bind=engine)

    try:
        user_id = str(uuid4())
        provider_id = str(uuid4())
        model_id = str(uuid4())
        agent_id = str(uuid4())
        now = utc_now()

        with TestingSessionLocal() as db:
            user = User(
                id=user_id,
                email=f"postgres-worker-{user_id[:8]}@example.com",
                password_hash=hash_password("postgres-worker-test-password"),
                role="reporter",
            )
            provider = AIProvider(
                id=provider_id,
                slug=f"pg-provider-{provider_id[:8]}",
                display_name="PostgreSQL Concurrency Test Provider",
                provider_type="openai_compatible",
                base_url="https://api.groq.com/openai/v1",
                credential_ciphertext=encrypt_provider_credential("postgres-mock-key"),
                enabled=True,
                created_by_user_id=user_id,
            )
            model = AIModel(
                id=model_id,
                provider_id=provider_id,
                model_key="postgres-mock-model",
                display_name="PostgreSQL Mock Model",
                max_context_tokens=8192,
                capabilities=["text"],
                supported_tasks=["draft"],
                billing_tier="free",
                license_name="Synthetic test license",
                commercial_use_allowed=True,
                enabled=True,
            )
            agent = AIAgentDefinition(
                id=agent_id,
                slug=f"pg-agent-{agent_id[:8]}",
                display_name="PostgreSQL Test Agent",
                description="Concurrency test agent",
                system_prompt_ciphertext=encrypt_ai_task_data(
                    "You are a synthetic test writer. Return a short draft only."
                ),
                supported_tasks=["draft"],
                allowed_roles=["reporter"],
                allowed_tools=[],
                enabled=True,
                prompt_version=1,
            )
            db.add(user)
            db.flush()
            db.add_all([provider, model, agent])
            db.flush()
            policy = AIGatewayPolicy(
                id="default",
                ai_enabled=True,
                autonomy_level=1,
                allow_paid_models=False,
                daily_request_limit=20,
                daily_token_limit=100000,
                monthly_budget_usd=Decimal("0"),
                max_output_tokens=256,
                default_model_id=model_id,
                fallback_model_id=None,
                task_routes={"draft": model_id},
                updated_by_user_id=user_id,
                updated_at=now,
            )
            db.add(policy)
            for index in range(2):
                payload = json.dumps(
                    {
                        "content": f"Concurrent task content {index}",
                        "instruction": "Return a test draft.",
                    },
                    ensure_ascii=False,
                )
                db.add(
                    AIAgentTask(
                        id=str(uuid4()),
                        correlation_id=str(uuid4()),
                        agent_id=agent_id,
                        requested_by_user_id=user_id,
                        task_type="draft",
                        status="queued",
                        input_ciphertext=encrypt_ai_task_data(payload),
                        input_digest=hashlib.sha256(payload.encode("utf-8")).hexdigest(),
                        requires_human_review=True,
                        autonomy_level=1,
                        attempts=0,
                    )
                )
            db.commit()

        async def mock_complete(provider, model, **kwargs):
            await asyncio.sleep(0.15)
            return ChatCompletion(
                content="Concurrent synthetic draft; human review required.",
                input_tokens=24,
                output_tokens=12,
            )

        monkeypatch.setattr("app.ai_tasks.complete_chat", mock_complete)

        with ThreadPoolExecutor(max_workers=2) as executor:
            futures = [
                executor.submit(run_one_task, TestingSessionLocal),
                executor.submit(run_one_task, TestingSessionLocal),
            ]
            results = [future.result(timeout=20) for future in futures]

        assert results == [True, True]
        with TestingSessionLocal() as db:
            tasks = db.scalars(
                select(AIAgentTask).where(AIAgentTask.agent_id == agent_id)
            ).all()
            assert len(tasks) == 2
            assert all(task.status == "completed" for task in tasks)
            assert all(task.requires_human_review is True for task in tasks)
            assert all(task.lease_expires_at is None for task in tasks)

            runs = db.scalars(
                select(AIAgentRun).where(AIAgentRun.task_id.in_([task.id for task in tasks]))
            ).all()
            assert len(runs) == 2
            assert len({run.task_id for run in runs}) == 2
            assert all(run.status == "succeeded" for run in runs)

            usages = db.scalars(
                select(AIUsageRecord).where(AIUsageRecord.actor_user_id == user_id)
            ).all()
            assert len(usages) == 2
            assert all(usage.status == "succeeded" for usage in usages)
    finally:
        Base.metadata.drop_all(bind=engine)
        engine.dispose()
