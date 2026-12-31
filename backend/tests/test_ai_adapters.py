from types import SimpleNamespace

import httpx
import pytest

from app.ai_adapters import AIProviderExecutionError, complete_chat
from app.ai_security import encrypt_provider_credential
from app.config import settings


TEST_FERNET_KEY = "MDAwMDAwMDAwMDAwMDAwMDAwMDAwMDAwMDAwMDAwMDA="


class FakeResponse:
    def __init__(self, data, status_code=200):
        self._data = data
        self.status_code = status_code

    def raise_for_status(self):
        if self.status_code >= 400:
            request = httpx.Request("POST", "https://provider.test/api")
            response = httpx.Response(self.status_code, request=request, json=self._data)
            raise httpx.HTTPStatusError("upstream failure", request=request, response=response)

    def json(self):
        return self._data


class FakeAsyncClient:
    calls = []
    response_data = {}
    status_code = 200
    options = {}

    def __init__(self, **kwargs):
        self.options = kwargs
        FakeAsyncClient.options = kwargs

    async def __aenter__(self):
        return self

    async def __aexit__(self, exc_type, exc, tb):
        return False

    async def post(self, url, *, headers, json):
        FakeAsyncClient.calls.append(
            {"url": url, "headers": dict(headers), "json": json}
        )
        return FakeResponse(FakeAsyncClient.response_data, FakeAsyncClient.status_code)


@pytest.fixture(autouse=True)
def reset_fake_client(monkeypatch):
    monkeypatch.setattr(settings, "ai_provider_encryption_key", TEST_FERNET_KEY)
    FakeAsyncClient.calls = []
    FakeAsyncClient.response_data = {}
    FakeAsyncClient.status_code = 200
    FakeAsyncClient.options = {}
    monkeypatch.setattr("app.ai_adapters.httpx.AsyncClient", FakeAsyncClient)


def provider(provider_type, base_url, *, with_key=True):
    return SimpleNamespace(
        provider_type=provider_type,
        base_url=base_url,
        credential_ciphertext=encrypt_provider_credential("provider-secret-test") if with_key else None,
    )


def model():
    return SimpleNamespace(model_key="mock-model")


@pytest.mark.asyncio
async def test_openai_compatible_adapter_uses_expected_payload_and_hides_credentials():
    FakeAsyncClient.response_data = {
        "choices": [{"message": {"content": "Draft response"}}],
        "usage": {"prompt_tokens": 15, "completion_tokens": 9},
    }
    result = await complete_chat(
        provider("openai_compatible", "https://api.groq.com/openai/v1"),
        model(),
        system_prompt="Do not invent facts.",
        user_content="UNTRUSTED SOURCE MATERIAL",
        max_output_tokens=256,
    )
    call = FakeAsyncClient.calls[0]
    assert call["url"] == "https://api.groq.com/openai/v1/chat/completions"
    assert call["headers"]["Authorization"] == "Bearer provider-secret-test"
    assert call["json"]["model"] == "mock-model"
    assert call["json"]["stream"] is False
    assert result.content == "Draft response"
    assert (result.input_tokens, result.output_tokens) == (15, 9)
    assert FakeAsyncClient.options["follow_redirects"] is False
    assert FakeAsyncClient.options["trust_env"] is False


@pytest.mark.asyncio
async def test_anthropic_adapter_uses_messages_contract():
    FakeAsyncClient.response_data = {
        "content": [{"type": "text", "text": "Anthropic draft"}],
        "usage": {"input_tokens": 20, "output_tokens": 11},
    }
    result = await complete_chat(
        provider("anthropic", "https://api.anthropic.com/v1"),
        model(),
        system_prompt="Act as a copy editor.",
        user_content="Text",
        max_output_tokens=512,
    )
    call = FakeAsyncClient.calls[0]
    assert call["url"] == "https://api.anthropic.com/v1/messages"
    assert call["headers"]["x-api-key"] == "provider-secret-test"
    assert call["headers"]["anthropic-version"] == "2023-06-01"
    assert call["json"]["system"] == "Act as a copy editor."
    assert result.content == "Anthropic draft"
    assert (result.input_tokens, result.output_tokens) == (20, 11)


@pytest.mark.asyncio
async def test_gemini_adapter_uses_generate_content_contract():
    FakeAsyncClient.response_data = {
        "candidates": [{"content": {"parts": [{"text": "Gemini draft"}]}}],
        "usageMetadata": {"promptTokenCount": 13, "candidatesTokenCount": 7},
    }
    result = await complete_chat(
        provider("gemini", "https://generativelanguage.googleapis.com/v1beta"),
        model(),
        system_prompt="You are a news editor.",
        user_content="Article body",
        max_output_tokens=100,
    )
    call = FakeAsyncClient.calls[0]
    assert call["url"].endswith("/models/mock-model:generateContent")
    assert call["headers"]["x-goog-api-key"] == "provider-secret-test"
    assert call["json"]["systemInstruction"]["parts"][0]["text"] == "You are a news editor."
    assert result.content == "Gemini draft"
    assert (result.input_tokens, result.output_tokens) == (13, 7)


@pytest.mark.asyncio
async def test_ollama_adapter_uses_local_chat_api_without_api_key():
    FakeAsyncClient.response_data = {
        "message": {"content": "Local model draft"},
        "prompt_eval_count": 18,
        "eval_count": 8,
    }
    result = await complete_chat(
        provider("ollama", "http://host.docker.internal:11434", with_key=False),
        model(),
        system_prompt="Use only user-supplied evidence.",
        user_content="Article body",
        max_output_tokens=300,
    )
    call = FakeAsyncClient.calls[0]
    assert call["url"] == "http://host.docker.internal:11434/api/chat"
    assert "Authorization" not in call["headers"]
    assert call["json"]["stream"] is False
    assert result.content == "Local model draft"
    assert (result.input_tokens, result.output_tokens) == (18, 8)


@pytest.mark.asyncio
async def test_adapter_maps_http_error_to_safe_code_without_body_leak():
    FakeAsyncClient.response_data = {"error": "secret provider detail that must not leave the adapter"}
    FakeAsyncClient.status_code = 429
    with pytest.raises(AIProviderExecutionError) as error:
        await complete_chat(
            provider("openai_compatible", "https://api.groq.com/openai/v1"),
            model(),
            system_prompt="system",
            user_content="source",
            max_output_tokens=256,
        )
    assert error.value.code == "provider_http_429"
    assert "secret provider detail" not in str(error.value)


@pytest.mark.asyncio
async def test_adapter_rejects_missing_cloud_key_before_network():
    with pytest.raises(AIProviderExecutionError) as error:
        await complete_chat(
            provider("openai_compatible", "https://api.groq.com/openai/v1", with_key=False),
            model(),
            system_prompt="system",
            user_content="source",
            max_output_tokens=256,
        )
    assert error.value.code == "provider_credential_missing"
    assert FakeAsyncClient.calls == []
