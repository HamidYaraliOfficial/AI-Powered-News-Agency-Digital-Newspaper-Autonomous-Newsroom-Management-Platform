from urllib.parse import urlsplit

from cryptography.fernet import Fernet, InvalidToken

from app.config import settings


class AIProviderConfigurationError(ValueError):
    pass


class AIProviderCredentialError(RuntimeError):
    pass


OPENAI_COMPATIBLE_HOSTS = {
    "api.openai.com",
    "api.groq.com",
    "api.cerebras.ai",
    "router.huggingface.co",
    "openrouter.ai",
    "api.mistral.ai",
    "api.cloudflare.com",
    "api.together.xyz",
    "api.deepseek.com",
}
LOCAL_AI_HOSTS = {"localhost", "127.0.0.1", "host.docker.internal"}


def default_provider_url(provider_type: str) -> str:
    defaults = {
        "anthropic": "https://api.anthropic.com/v1",
        "gemini": "https://generativelanguage.googleapis.com/v1beta",
        "ollama": "http://host.docker.internal:11434",
    }
    if provider_type == "openai_compatible":
        raise AIProviderConfigurationError("An approved OpenAI-compatible provider base URL is required")
    if provider_type not in defaults:
        raise AIProviderConfigurationError("Unsupported AI provider type")
    return defaults[provider_type]


def validate_provider_url(provider_type: str, raw_url: str | None) -> str:
    url = (raw_url or default_provider_url(provider_type)).strip().rstrip("/")
    try:
        parts = urlsplit(url)
        hostname = (parts.hostname or "").lower()
        port = parts.port
    except ValueError as exc:
        raise AIProviderConfigurationError("Provider base URL is malformed") from exc

    if parts.username or parts.password or parts.query or parts.fragment:
        raise AIProviderConfigurationError("Provider URL cannot contain credentials, query strings or fragments")

    if provider_type == "ollama":
        if parts.scheme != "http" or hostname not in LOCAL_AI_HOSTS or port not in {11434, 1234}:
            raise AIProviderConfigurationError(
                "Local model endpoints are restricted to localhost or host.docker.internal on approved ports"
            )
        return url

    if parts.scheme != "https" or port not in {None, 443}:
        raise AIProviderConfigurationError("Cloud AI provider endpoints must use HTTPS on the standard port")

    allowed_hosts = {
        "anthropic": {"api.anthropic.com"},
        "gemini": {"generativelanguage.googleapis.com"},
        "openai_compatible": OPENAI_COMPATIBLE_HOSTS,
    }
    if hostname not in allowed_hosts.get(provider_type, set()):
        raise AIProviderConfigurationError("Provider host is not in the approved outbound endpoint allowlist")
    return url


def _fernet() -> Fernet:
    key = settings.ai_provider_encryption_key
    if not key:
        raise AIProviderCredentialError("AI_PROVIDER_ENCRYPTION_KEY is not configured")
    try:
        return Fernet(key.encode("utf-8"))
    except (ValueError, TypeError) as exc:
        raise AIProviderCredentialError("AI_PROVIDER_ENCRYPTION_KEY is invalid") from exc


def encrypt_provider_credential(api_key: str) -> str:
    if not api_key or not api_key.strip():
        raise AIProviderCredentialError("API credential cannot be empty")
    return _fernet().encrypt(api_key.strip().encode("utf-8")).decode("ascii")


def decrypt_provider_credential(ciphertext: str) -> str:
    try:
        return _fernet().decrypt(ciphertext.encode("ascii")).decode("utf-8")
    except (InvalidToken, UnicodeDecodeError, ValueError) as exc:
        raise AIProviderCredentialError("Stored provider credential cannot be decrypted") from exc



def _task_fernet() -> Fernet:
    key = settings.ai_task_encryption_key
    if not key:
        raise AIProviderCredentialError("AI_TASK_ENCRYPTION_KEY is not configured")
    try:
        return Fernet(key.encode("utf-8"))
    except (ValueError, TypeError) as exc:
        raise AIProviderCredentialError("AI_TASK_ENCRYPTION_KEY is invalid") from exc


def encrypt_ai_task_data(value: str) -> str:
    return _task_fernet().encrypt(value.encode("utf-8")).decode("ascii")


def decrypt_ai_task_data(ciphertext: str) -> str:
    try:
        return _task_fernet().decrypt(ciphertext.encode("ascii")).decode("utf-8")
    except (InvalidToken, UnicodeDecodeError, ValueError) as exc:
        raise AIProviderCredentialError("Stored AI task data cannot be decrypted") from exc
