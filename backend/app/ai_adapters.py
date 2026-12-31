from dataclasses import dataclass

import httpx

from app.ai_security import (
    AIProviderConfigurationError,
    AIProviderCredentialError,
    decrypt_provider_credential,
    validate_provider_url,
)
from app.models import AIModel, AIProvider


@dataclass(frozen=True)
class ChatCompletion:
    content: str
    input_tokens: int
    output_tokens: int


class AIProviderExecutionError(RuntimeError):
    def __init__(self, code: str):
        super().__init__(code)
        self.code = code


def _extract_openai_compatible(data: dict) -> ChatCompletion:
    choices = data.get("choices")
    if not isinstance(choices, list) or not choices:
        raise AIProviderExecutionError("provider_invalid_response")
    message = choices[0].get("message") or {}
    content = message.get("content")
    if isinstance(content, list):
        content = "\n".join(
            part.get("text", "")
            for part in content
            if isinstance(part, dict) and part.get("type") == "text"
        )
    if not isinstance(content, str) or not content.strip():
        raise AIProviderExecutionError("provider_empty_response")
    usage = data.get("usage") or {}
    return ChatCompletion(
        content=content.strip(),
        input_tokens=int(usage.get("prompt_tokens") or usage.get("input_tokens") or 0),
        output_tokens=int(usage.get("completion_tokens") or usage.get("output_tokens") or 0),
    )


async def complete_chat(
    provider: AIProvider,
    model: AIModel,
    *,
    system_prompt: str,
    user_content: str,
    max_output_tokens: int,
    timeout_seconds: float = 45.0,
) -> ChatCompletion:
    try:
        base_url = validate_provider_url(provider.provider_type, provider.base_url)
    except AIProviderConfigurationError as exc:
        raise AIProviderExecutionError("provider_endpoint_rejected") from exc

    api_key: str | None = None
    if provider.provider_type != "ollama":
        if not provider.credential_ciphertext:
            raise AIProviderExecutionError("provider_credential_missing")
        try:
            api_key = decrypt_provider_credential(provider.credential_ciphertext)
        except AIProviderCredentialError as exc:
            raise AIProviderExecutionError("provider_credential_unavailable") from exc

    headers = {"Accept": "application/json", "Content-Type": "application/json"}
    if provider.provider_type == "openai_compatible":
        headers["Authorization"] = f"Bearer {api_key}"
        url = base_url.rstrip("/") + "/chat/completions"
        body = {
            "model": model.model_key,
            "messages": [
                {"role": "system", "content": system_prompt},
                {"role": "user", "content": user_content},
            ],
            "max_tokens": max_output_tokens,
            "temperature": 0.25,
            "stream": False,
        }
    elif provider.provider_type == "anthropic":
        headers["x-api-key"] = api_key or ""
        headers["anthropic-version"] = "2023-06-01"
        url = base_url.rstrip("/") + "/messages"
        body = {
            "model": model.model_key,
            "system": system_prompt,
            "messages": [{"role": "user", "content": user_content}],
            "max_tokens": max_output_tokens,
            "temperature": 0.25,
        }
    elif provider.provider_type == "gemini":
        headers["x-goog-api-key"] = api_key or ""
        url = base_url.rstrip("/") + f"/models/{model.model_key}:generateContent"
        body = {
            "systemInstruction": {"parts": [{"text": system_prompt}]},
            "contents": [{"role": "user", "parts": [{"text": user_content}]}],
            "generationConfig": {"maxOutputTokens": max_output_tokens, "temperature": 0.25},
        }
    elif provider.provider_type == "ollama":
        url = base_url.rstrip("/") + "/api/chat"
        body = {
            "model": model.model_key,
            "messages": [
                {"role": "system", "content": system_prompt},
                {"role": "user", "content": user_content},
            ],
            "stream": False,
            "options": {"num_predict": max_output_tokens, "temperature": 0.25},
        }
    else:
        raise AIProviderExecutionError("provider_type_not_supported")

    timeout = httpx.Timeout(timeout_seconds, connect=6.0)
    try:
        async with httpx.AsyncClient(
            timeout=timeout,
            follow_redirects=False,
            trust_env=False,
            limits=httpx.Limits(max_connections=5, max_keepalive_connections=2),
        ) as client:
            response = await client.post(url, headers=headers, json=body)
            response.raise_for_status()
            data = response.json()
    except httpx.TimeoutException as exc:
        raise AIProviderExecutionError("provider_timeout") from exc
    except httpx.HTTPStatusError as exc:
        raise AIProviderExecutionError(f"provider_http_{exc.response.status_code}") from exc
    except httpx.RequestError as exc:
        raise AIProviderExecutionError("provider_network_error") from exc
    except ValueError as exc:
        raise AIProviderExecutionError("provider_invalid_json") from exc

    try:
        if provider.provider_type == "openai_compatible":
            return _extract_openai_compatible(data)
        if provider.provider_type == "anthropic":
            blocks = data.get("content") or []
            content = "\n".join(
                block.get("text", "")
                for block in blocks
                if isinstance(block, dict) and block.get("type") == "text"
            )
            usage = data.get("usage") or {}
            input_tokens = int(usage.get("input_tokens") or 0)
            output_tokens = int(usage.get("output_tokens") or 0)
        elif provider.provider_type == "gemini":
            candidates = data.get("candidates") or []
            if not candidates:
                raise AIProviderExecutionError("provider_empty_response")
            parts = (candidates[0].get("content") or {}).get("parts") or []
            content = "\n".join(
                part.get("text", "")
                for part in parts
                if isinstance(part, dict) and isinstance(part.get("text"), str)
            )
            usage = data.get("usageMetadata") or {}
            input_tokens = int(usage.get("promptTokenCount") or 0)
            output_tokens = int(usage.get("candidatesTokenCount") or 0)
        else:
            message = data.get("message") or {}
            content = message.get("content")
            usage = data
            input_tokens = int(data.get("prompt_eval_count") or 0)
            output_tokens = int(data.get("eval_count") or 0)
        if not isinstance(content, str) or not content.strip():
            raise AIProviderExecutionError("provider_empty_response")
        return ChatCompletion(
            content=content.strip(),
            input_tokens=input_tokens,
            output_tokens=output_tokens,
        )
    except AIProviderExecutionError:
        raise
    except (AttributeError, TypeError, ValueError, KeyError) as exc:
        raise AIProviderExecutionError("provider_invalid_response") from exc
