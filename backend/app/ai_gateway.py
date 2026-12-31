from datetime import datetime, time, timedelta, timezone
from decimal import Decimal
from uuid import uuid4

from fastapi import APIRouter, Depends, HTTPException, Query, Request, status
from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.ai_security import (
    AIProviderConfigurationError,
    AIProviderCredentialError,
    encrypt_provider_credential,
    validate_provider_url,
)
from app.audit_service import add_audit_event
from app.database import get_db
from app.dependencies import require_roles
from app.models import AIModel, AIProvider, AIGatewayPolicy, AIUsageRecord, AIAgentTask, User, utc_now
from app.schemas import (
    AIModelCreate,
    AIModelResponse,
    AIModelUpdate,
    AIProviderCreate,
    AIProviderResponse,
    AIProviderUpdate,
    AIGatewayPolicyResponse,
    AIGatewayPolicyUpdate,
    AIUsageSummaryResponse,
    EmergencyStopRequest,
    EmergencyStopResponse,
    EmergencyRecoveryRequest,
    EmergencyRecoveryResponse,
)


router = APIRouter(prefix="/api/ai/admin", tags=["ai-gateway-admin"])
ADMIN = require_roles("super_admin")


def _provider_response(provider: AIProvider) -> AIProviderResponse:
    return AIProviderResponse(
        id=provider.id,
        slug=provider.slug,
        display_name=provider.display_name,
        provider_type=provider.provider_type,
        base_url=provider.base_url,
        has_credential=bool(provider.credential_ciphertext),
        enabled=provider.enabled,
        created_at=provider.created_at,
        updated_at=provider.updated_at,
    )


def _model_response(model: AIModel, provider: AIProvider) -> AIModelResponse:
    return AIModelResponse(
        id=model.id,
        provider_id=model.provider_id,
        provider_slug=provider.slug,
        model_key=model.model_key,
        display_name=model.display_name,
        max_context_tokens=model.max_context_tokens,
        capabilities=model.capabilities,
        supported_tasks=model.supported_tasks,
        billing_tier=model.billing_tier,
        license_name=model.license_name,
        commercial_use_allowed=model.commercial_use_allowed,
        input_cost_per_million=float(model.input_cost_per_million) if model.input_cost_per_million is not None else None,
        output_cost_per_million=float(model.output_cost_per_million) if model.output_cost_per_million is not None else None,
        enabled=model.enabled,
        created_at=model.created_at,
        updated_at=model.updated_at,
    )


def _policy_record(db: Session) -> AIGatewayPolicy:
    policy = db.get(AIGatewayPolicy, "default")
    if policy is None:
        policy = AIGatewayPolicy(id="default")
        db.add(policy)
        db.commit()
        db.refresh(policy)
    return policy


def _policy_response(policy: AIGatewayPolicy) -> AIGatewayPolicyResponse:
    return AIGatewayPolicyResponse(
        ai_enabled=policy.ai_enabled,
        emergency_kill_switch=policy.emergency_kill_switch,
        emergency_kill_reason=policy.emergency_kill_reason,
        emergency_kill_triggered_at=policy.emergency_kill_triggered_at,
        emergency_kill_triggered_by_user_id=policy.emergency_kill_triggered_by_user_id,
        emergency_kill_recovered_at=policy.emergency_kill_recovered_at,
        emergency_kill_recovered_by_user_id=policy.emergency_kill_recovered_by_user_id,
        autonomy_level=policy.autonomy_level,
        allow_paid_models=policy.allow_paid_models,
        daily_request_limit=policy.daily_request_limit,
        daily_token_limit=policy.daily_token_limit,
        monthly_budget_usd=float(policy.monthly_budget_usd) if policy.monthly_budget_usd is not None else None,
        max_output_tokens=policy.max_output_tokens,
        default_model_id=policy.default_model_id,
        fallback_model_id=policy.fallback_model_id,
        task_routes=policy.task_routes or {},
        updated_by_user_id=policy.updated_by_user_id,
        updated_at=policy.updated_at,
    )


def _validate_model_policy(
    db: Session,
    *,
    model_id: str | None,
    allow_paid_models: bool,
    route_task: str | None = None,
) -> AIModel | None:
    if model_id is None:
        return None
    model = db.get(AIModel, model_id)
    if model is None or not model.enabled:
        raise HTTPException(status_code=422, detail="Configured AI model does not exist or is disabled")
    provider = db.get(AIProvider, model.provider_id)
    if provider is None or not provider.enabled:
        raise HTTPException(status_code=422, detail="Configured AI model provider is disabled")
    if provider.provider_type != "ollama" and not provider.credential_ciphertext:
        raise HTTPException(status_code=422, detail="Configured cloud AI provider has no stored credential")
    if model.billing_tier == "unknown":
        raise HTTPException(
            status_code=422,
            detail="AI model billing terms must be verified before execution",
        )
    if not allow_paid_models and model.billing_tier != "free":
        raise HTTPException(
            status_code=422,
            detail="Paid models are blocked while paid-model use is disabled",
        )
    if model.commercial_use_allowed is not True:
        raise HTTPException(
            status_code=422,
            detail="Commercial use must be explicitly permitted by the recorded model license",
        )
    if model.billing_tier == "paid" and (
        model.input_cost_per_million is None or model.output_cost_per_million is None
    ):
        raise HTTPException(
            status_code=422,
            detail="Paid model input and output prices must be explicitly recorded",
        )
    if route_task and model.supported_tasks and route_task not in model.supported_tasks:
        raise HTTPException(status_code=422, detail=f"Model is not approved for task type: {route_task}")
    return model


@router.get("/providers", response_model=list[AIProviderResponse])
def list_ai_providers(
    db: Session = Depends(get_db),
    user: User = Depends(ADMIN),
) -> list[AIProviderResponse]:
    providers = db.scalars(select(AIProvider).order_by(AIProvider.slug)).all()
    return [_provider_response(provider) for provider in providers]


@router.post("/providers", response_model=AIProviderResponse, status_code=status.HTTP_201_CREATED)
def create_ai_provider(
    payload: AIProviderCreate,
    request: Request,
    db: Session = Depends(get_db),
    user: User = Depends(ADMIN),
) -> AIProviderResponse:
    try:
        base_url = validate_provider_url(payload.provider_type, payload.base_url)
        if payload.provider_type != "ollama" and not payload.api_key:
            raise AIProviderCredentialError("A credential is required for cloud AI providers")
        encrypted = encrypt_provider_credential(payload.api_key) if payload.api_key else None
    except (AIProviderConfigurationError, AIProviderCredentialError) as exc:
        raise HTTPException(status_code=422, detail=str(exc))

    provider = AIProvider(
        slug=payload.slug,
        display_name=payload.display_name,
        provider_type=payload.provider_type,
        base_url=base_url,
        credential_ciphertext=encrypted,
        enabled=payload.enabled,
        created_by_user_id=user.id,
    )
    db.add(provider)
    try:
        db.flush()
        add_audit_event(
            db,
            action="ai.provider_created",
            resource_type="ai_provider",
            resource_id=provider.id,
            actor_user_id=user.id,
            metadata={
                "slug": provider.slug,
                "provider_type": provider.provider_type,
                "enabled": provider.enabled,
                "credential_present": bool(encrypted),
            },
            request_id=getattr(request.state, "request_id", None),
        )
        db.commit()
        db.refresh(provider)
    except IntegrityError:
        db.rollback()
        raise HTTPException(status_code=409, detail="An AI provider with this slug already exists")
    return _provider_response(provider)


@router.patch("/providers/{provider_id}", response_model=AIProviderResponse)
def update_ai_provider(
    provider_id: str,
    payload: AIProviderUpdate,
    request: Request,
    db: Session = Depends(get_db),
    user: User = Depends(ADMIN),
) -> AIProviderResponse:
    provider = db.scalar(select(AIProvider).where(AIProvider.id == provider_id).with_for_update())
    if provider is None:
        raise HTTPException(status_code=404, detail="AI provider not found")
    changes = payload.model_dump(exclude_unset=True)
    metadata: dict = {}
    if "display_name" in changes and changes["display_name"] is not None:
        provider.display_name = changes["display_name"]
    if "base_url" in changes and changes["base_url"] is not None:
        try:
            provider.base_url = validate_provider_url(provider.provider_type, changes["base_url"])
        except AIProviderConfigurationError as exc:
            raise HTTPException(status_code=422, detail=str(exc))
        metadata["base_url_changed"] = True
    if "api_key" in changes and changes["api_key"] is not None:
        try:
            provider.credential_ciphertext = encrypt_provider_credential(changes["api_key"])
        except AIProviderCredentialError as exc:
            raise HTTPException(status_code=503, detail=str(exc))
        metadata["credential_rotated"] = True
    if "enabled" in changes and changes["enabled"] is not None:
        if changes["enabled"] and provider.provider_type != "ollama" and not provider.credential_ciphertext:
            raise HTTPException(status_code=409, detail="A cloud provider requires a credential before activation")
        provider.enabled = changes["enabled"]
        metadata["enabled"] = provider.enabled

    provider.updated_at = utc_now()
    add_audit_event(
        db,
        action="ai.provider_updated",
        resource_type="ai_provider",
        resource_id=provider.id,
        actor_user_id=user.id,
        metadata=metadata,
        request_id=getattr(request.state, "request_id", None),
    )
    db.commit()
    db.refresh(provider)
    return _provider_response(provider)


@router.post("/providers/{provider_id}/credential", response_model=AIProviderResponse)
def rotate_ai_provider_credential(
    provider_id: str,
    payload: AIProviderUpdate,
    request: Request,
    db: Session = Depends(get_db),
    user: User = Depends(ADMIN),
) -> AIProviderResponse:
    if not payload.api_key:
        raise HTTPException(status_code=422, detail="A non-empty api_key is required")
    provider = db.scalar(select(AIProvider).where(AIProvider.id == provider_id).with_for_update())
    if provider is None:
        raise HTTPException(status_code=404, detail="AI provider not found")
    try:
        provider.credential_ciphertext = encrypt_provider_credential(payload.api_key)
    except AIProviderCredentialError as exc:
        raise HTTPException(status_code=503, detail=str(exc))
    provider.updated_at = utc_now()
    add_audit_event(
        db,
        action="ai.provider_credential_rotated",
        resource_type="ai_provider",
        resource_id=provider.id,
        actor_user_id=user.id,
        metadata={"credential_rotated": True},
        request_id=getattr(request.state, "request_id", None),
    )
    db.commit()
    db.refresh(provider)
    return _provider_response(provider)


@router.get("/models", response_model=list[AIModelResponse])
def list_ai_models(
    provider_id: str | None = None,
    db: Session = Depends(get_db),
    user: User = Depends(ADMIN),
) -> list[AIModelResponse]:
    statement = select(AIModel, AIProvider).join(AIProvider, AIProvider.id == AIModel.provider_id)
    if provider_id:
        statement = statement.where(AIModel.provider_id == provider_id)
    rows = db.execute(statement.order_by(AIProvider.slug, AIModel.model_key)).all()
    return [_model_response(model, provider) for model, provider in rows]


@router.post("/models", response_model=AIModelResponse, status_code=status.HTTP_201_CREATED)
def create_ai_model(
    payload: AIModelCreate,
    request: Request,
    db: Session = Depends(get_db),
    user: User = Depends(ADMIN),
) -> AIModelResponse:
    provider = db.get(AIProvider, payload.provider_id)
    if provider is None:
        raise HTTPException(status_code=404, detail="AI provider not found")
    model = AIModel(
        provider_id=provider.id,
        model_key=payload.model_key.strip(),
        display_name=payload.display_name,
        max_context_tokens=payload.max_context_tokens,
        capabilities=payload.capabilities,
        supported_tasks=payload.supported_tasks,
        billing_tier=payload.billing_tier,
        license_name=payload.license_name,
        commercial_use_allowed=payload.commercial_use_allowed,
        input_cost_per_million=payload.input_cost_per_million,
        output_cost_per_million=payload.output_cost_per_million,
        enabled=payload.enabled,
    )
    db.add(model)
    try:
        db.flush()
        add_audit_event(
            db,
            action="ai.model_created",
            resource_type="ai_model",
            resource_id=model.id,
            actor_user_id=user.id,
            metadata={
                "provider_slug": provider.slug,
                "model_key": model.model_key,
                "billing_tier": model.billing_tier,
                "commercial_use_allowed": model.commercial_use_allowed,
            },
            request_id=getattr(request.state, "request_id", None),
        )
        db.commit()
        db.refresh(model)
    except IntegrityError:
        db.rollback()
        raise HTTPException(status_code=409, detail="This provider already has a model with that key")
    return _model_response(model, provider)


@router.patch("/models/{model_id}", response_model=AIModelResponse)
def update_ai_model(
    model_id: str,
    payload: AIModelUpdate,
    request: Request,
    db: Session = Depends(get_db),
    user: User = Depends(ADMIN),
) -> AIModelResponse:
    model = db.scalar(select(AIModel).where(AIModel.id == model_id).with_for_update())
    if model is None:
        raise HTTPException(status_code=404, detail="AI model not found")
    provider = db.get(AIProvider, model.provider_id)
    changes = payload.model_dump(exclude_unset=True)
    for field, value in changes.items():
        setattr(model, field, value)
    model.updated_at = utc_now()
    add_audit_event(
        db,
        action="ai.model_updated",
        resource_type="ai_model",
        resource_id=model.id,
        actor_user_id=user.id,
        metadata={
            "changed_fields": sorted(changes.keys()),
            "billing_tier": model.billing_tier,
            "enabled": model.enabled,
        },
        request_id=getattr(request.state, "request_id", None),
    )
    db.commit()
    db.refresh(model)
    return _model_response(model, provider)


@router.get("/policy", response_model=AIGatewayPolicyResponse)
def get_ai_gateway_policy(
    db: Session = Depends(get_db),
    user: User = Depends(ADMIN),
) -> AIGatewayPolicyResponse:
    return _policy_response(_policy_record(db))


@router.patch("/policy", response_model=AIGatewayPolicyResponse)
def update_ai_gateway_policy(
    payload: AIGatewayPolicyUpdate,
    request: Request,
    db: Session = Depends(get_db),
    user: User = Depends(ADMIN),
) -> AIGatewayPolicyResponse:
    policy = _policy_record(db)
    if policy.emergency_kill_switch and (payload.ai_enabled or payload.autonomy_level > 0):
        raise HTTPException(status_code=409, detail="Emergency AI kill switch is active; use the audited recovery procedure first")
    if payload.ai_enabled and payload.autonomy_level == 0:
        raise HTTPException(status_code=422, detail="AI cannot be enabled while autonomy level is 0")
    if payload.default_model_id:
        _validate_model_policy(
            db, model_id=payload.default_model_id, allow_paid_models=payload.allow_paid_models
        )
    if payload.fallback_model_id:
        _validate_model_policy(
            db, model_id=payload.fallback_model_id, allow_paid_models=payload.allow_paid_models
        )
    for task_name, model_id in payload.task_routes.items():
        if not task_name or len(task_name) > 80:
            raise HTTPException(status_code=422, detail="Task route names must be 1–80 characters")
        _validate_model_policy(
            db,
            model_id=model_id,
            allow_paid_models=payload.allow_paid_models,
            route_task=task_name,
        )

    previous = {
        "ai_enabled": policy.ai_enabled,
        "autonomy_level": policy.autonomy_level,
        "allow_paid_models": policy.allow_paid_models,
    }
    for field, value in payload.model_dump().items():
        setattr(policy, field, value)
    policy.updated_by_user_id = user.id
    policy.updated_at = utc_now()
    add_audit_event(
        db,
        action="ai.gateway_policy_updated",
        resource_type="ai_gateway_policy",
        resource_id=policy.id,
        actor_user_id=user.id,
        metadata={
            "previous": previous,
            "ai_enabled": policy.ai_enabled,
            "autonomy_level": policy.autonomy_level,
            "allow_paid_models": policy.allow_paid_models,
        },
        request_id=getattr(request.state, "request_id", None),
    )
    db.commit()
    db.refresh(policy)
    return _policy_response(policy)


@router.post("/emergency-stop", response_model=EmergencyStopResponse)
def activate_emergency_ai_stop(
    payload: EmergencyStopRequest,
    request: Request,
    db: Session = Depends(get_db),
    user: User = Depends(ADMIN),
) -> EmergencyStopResponse:
    policy = db.scalar(
        select(AIGatewayPolicy)
        .where(AIGatewayPolicy.id == "default")
        .with_for_update()
    )
    if policy is None:
        policy = AIGatewayPolicy(id="default")
        db.add(policy)
        db.flush()

    now = utc_now()
    reason = payload.reason.strip()
    policy.emergency_kill_switch = True
    policy.emergency_kill_reason = reason
    policy.emergency_kill_triggered_at = now
    policy.emergency_kill_triggered_by_user_id = user.id
    policy.emergency_kill_recovered_at = None
    policy.emergency_kill_recovered_by_user_id = None
    policy.updated_by_user_id = user.id
    policy.updated_at = now

    queued = db.scalars(
        select(AIAgentTask)
        .where(AIAgentTask.status == "queued")
        .with_for_update()
    ).all()
    for task in queued:
        task.status = "cancelled"
        task.stop_requested_at = now
        task.stop_reason = reason[:500]
        task.error_code = "emergency_kill_switch"
        task.lease_expires_at = None
        task.completed_at = now
        task.updated_at = now

    running = db.scalars(
        select(AIAgentTask)
        .where(AIAgentTask.status == "running")
        .with_for_update()
    ).all()
    for task in running:
        task.stop_requested_at = now
        task.stop_reason = reason[:500]
        task.error_code = "emergency_kill_switch"
        task.updated_at = now

    add_audit_event(
        db,
        action="ai.emergency_kill_switch_activated",
        resource_type="ai_gateway_policy",
        resource_id=policy.id,
        actor_user_id=user.id,
        metadata={
            "reason": reason,
            "queued_cancelled": len(queued),
            "running_stop_requested": len(running),
        },
        request_id=getattr(request.state, "request_id", None),
    )
    db.commit()
    db.refresh(policy)
    return EmergencyStopResponse(
        emergency_kill_switch=True,
        reason=reason,
        triggered_at=now,
        queued_cancelled=len(queued),
        running_stop_requested=len(running),
    )


@router.post("/emergency-stop/recover", response_model=EmergencyRecoveryResponse)
def recover_from_emergency_ai_stop(
    payload: EmergencyRecoveryRequest,
    request: Request,
    db: Session = Depends(get_db),
    user: User = Depends(ADMIN),
) -> EmergencyRecoveryResponse:
    policy = db.scalar(
        select(AIGatewayPolicy)
        .where(AIGatewayPolicy.id == "default")
        .with_for_update()
    )
    if policy is None or not policy.emergency_kill_switch:
        raise HTTPException(status_code=409, detail="The emergency AI kill switch is not active")

    now = utc_now()
    policy.emergency_kill_switch = False
    # Recovery clears the latch but deliberately does not re-enable AI.
    policy.ai_enabled = False
    policy.autonomy_level = 0
    policy.emergency_kill_recovered_at = now
    policy.emergency_kill_recovered_by_user_id = user.id
    policy.updated_by_user_id = user.id
    policy.updated_at = now
    add_audit_event(
        db,
        action="ai.emergency_kill_switch_recovered",
        resource_type="ai_gateway_policy",
        resource_id=policy.id,
        actor_user_id=user.id,
        metadata={
            "reason": payload.reason.strip(),
            "ai_remains_disabled": True,
            "autonomy_level": 0,
        },
        request_id=getattr(request.state, "request_id", None),
    )
    db.commit()
    return EmergencyRecoveryResponse(
        emergency_kill_switch=False,
        ai_enabled=False,
        autonomy_level=0,
        recovered_at=now,
        message="Emergency latch cleared. AI remains disabled at autonomy level 0; a separate policy change is required before reactivation.",
    )


@router.get("/resolve-model")
def resolve_ai_model_for_task(
    task_type: str = Query(min_length=1, max_length=80),
    db: Session = Depends(get_db),
    user: User = Depends(ADMIN),
) -> dict:
    policy = _policy_record(db)
    if policy.emergency_kill_switch or not policy.ai_enabled or policy.autonomy_level == 0:
        raise HTTPException(status_code=409, detail="AI execution is disabled by the global safety policy")
    model_id = (policy.task_routes or {}).get(task_type) or policy.default_model_id
    if not model_id:
        raise HTTPException(status_code=404, detail="No model is configured for this task")
    model = _validate_model_policy(
        db,
        model_id=model_id,
        allow_paid_models=policy.allow_paid_models,
        route_task=task_type,
    )
    provider = db.get(AIProvider, model.provider_id)
    return {
        "task_type": task_type,
        "provider_slug": provider.slug,
        "model_id": model.id,
        "model_key": model.model_key,
        "billing_tier": model.billing_tier,
        "max_output_tokens": policy.max_output_tokens,
        "fallback_model_id": policy.fallback_model_id,
        "execution_allowed": True,
    }


@router.get("/usage", response_model=AIUsageSummaryResponse)
def get_ai_usage_summary(
    db: Session = Depends(get_db),
    user: User = Depends(ADMIN),
) -> AIUsageSummaryResponse:
    now = datetime.now(timezone.utc)
    today_start = datetime.combine(now.date(), time.min, tzinfo=timezone.utc)
    month_start = datetime(now.year, now.month, 1, tzinfo=timezone.utc)

    def usage_since(start: datetime):
        return db.execute(
            select(
                func.count(AIUsageRecord.id),
                func.sum(AIUsageRecord.input_tokens),
                func.sum(AIUsageRecord.output_tokens),
                func.sum(AIUsageRecord.estimated_cost_usd),
            ).where(AIUsageRecord.created_at >= start)
        ).one()

    today = usage_since(today_start)
    month = usage_since(month_start)
    successful = db.scalar(
        select(func.count(AIUsageRecord.id)).where(
            AIUsageRecord.created_at >= today_start,
            AIUsageRecord.status == "succeeded",
        )
    ) or 0
    failed = db.scalar(
        select(func.count(AIUsageRecord.id)).where(
            AIUsageRecord.created_at >= today_start,
            AIUsageRecord.status == "failed",
        )
    ) or 0
    return AIUsageSummaryResponse(
        requests_today=int(today[0] or 0),
        successful_today=int(successful),
        failed_today=int(failed),
        input_tokens_today=int(today[1] or 0),
        output_tokens_today=int(today[2] or 0),
        estimated_cost_today_usd=float(today[3] or 0),
        requests_this_month=int(month[0] or 0),
        estimated_cost_this_month_usd=float(month[3] or 0),
    )
