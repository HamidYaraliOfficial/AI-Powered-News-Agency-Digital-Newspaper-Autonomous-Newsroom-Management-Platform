from functools import lru_cache
from typing import Literal
from urllib.parse import urlparse

from cryptography.fernet import Fernet
from pydantic import Field, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", env_ignore_empty=True, extra="ignore")

    app_env: Literal["development", "test", "production"] = "development"
    jwt_secret_key: str = Field(
        default="local-development-secret-change-this-before-production-1234",
        min_length=32,
    )
    jwt_issuer: str = "newsroom-api"
    jwt_audience: str = "newsroom-client"
    access_token_minutes: int = Field(default=10, ge=1, le=60)
    refresh_token_days: int = Field(default=14, ge=1, le=90)
    database_url: str = "sqlite:///./newsroom.db"
    cookie_secure: bool = False
    cookie_samesite: Literal["lax", "strict", "none"] = "strict"
    cookie_domain: str | None = None
    tip_pii_encryption_key: str = ""
    mfa_encryption_key: str = ""
    ai_provider_encryption_key: str = ""
    ai_task_encryption_key: str = ""
    newsletter_pii_encryption_key: str = ""
    feedback_pii_encryption_key: str = ""
    media_storage_root: str = "/var/lib/newsroom/media"
    media_upload_max_bytes: int = Field(default=20 * 1024 * 1024, ge=1024 * 1024, le=50 * 1024 * 1024)
    clamd_host: str | None = None
    clamd_port: int = Field(default=3310, ge=1, le=65535)
    clamd_timeout_seconds: float = Field(default=30.0, ge=1.0, le=120.0)
    ai_worker_poll_seconds: float = Field(default=2.0, ge=0.1, le=60.0)
    newsletter_worker_poll_seconds: float = Field(default=15.0, ge=1.0, le=300.0)
    notification_digest_worker_poll_seconds: float = Field(default=60.0, ge=5.0, le=3600.0)
    notification_digest_hour_utc: int = Field(default=8, ge=0, le=23)
    notification_digest_retention_days: int = Field(default=180, ge=30, le=3650)
    ai_task_lease_minutes: int = Field(default=5, ge=1, le=30)
    redis_url: str | None = None
    require_email_verification: bool = False
    auth_login_lockout_threshold: int = Field(default=5, ge=3, le=20)
    auth_login_failure_reset_minutes: int = Field(default=30, ge=5, le=1440)
    smtp_host: str | None = None
    smtp_port: int = Field(default=587, ge=1, le=65535)
    smtp_username: str | None = None
    smtp_password: str | None = None
    smtp_from_email: str | None = None
    smtp_starttls: bool = True
    public_app_url: str = "http://localhost:3000"
    cors_origins: str = "http://localhost:3000"

    @model_validator(mode="after")
    def validate_production_secrets(self):
        if self.app_env == "production":
            if self.jwt_secret_key.startswith("local-development-") or len(self.jwt_secret_key) < 48:
                raise ValueError("A unique production JWT_SECRET_KEY with at least 48 characters is required.")
            if not self.cookie_secure:
                raise ValueError("COOKIE_SECURE must be true in production.")
            if self.cookie_samesite == "none" and not self.cookie_secure:
                raise ValueError("SameSite=None requires secure cookies.")
            if "*" in self.allowed_origins:
                raise ValueError("Wildcard CORS origins are not allowed in production.")
            if not self.tip_pii_encryption_key:
                raise ValueError("TIP_PII_ENCRYPTION_KEY is required in production.")
            if not self.mfa_encryption_key:
                raise ValueError("MFA_ENCRYPTION_KEY is required in production.")
            if not self.ai_provider_encryption_key:
                raise ValueError("AI_PROVIDER_ENCRYPTION_KEY is required in production.")
            if not self.ai_task_encryption_key:
                raise ValueError("AI_TASK_ENCRYPTION_KEY is required in production.")
            if not self.newsletter_pii_encryption_key:
                raise ValueError("NEWSLETTER_PII_ENCRYPTION_KEY is required in production.")
            if not self.feedback_pii_encryption_key:
                raise ValueError("FEEDBACK_PII_ENCRYPTION_KEY is required in production.")
            if not self.media_storage_root.startswith("/"):
                raise ValueError("MEDIA_STORAGE_ROOT must be an absolute path in production.")
            if not self.redis_url:
                raise ValueError("REDIS_URL is required in production for distributed rate limiting.")
            if not self.require_email_verification:
                raise ValueError("REQUIRE_EMAIL_VERIFICATION must be enabled in production.")
            if not self.smtp_host or not self.smtp_from_email:
                raise ValueError("SMTP_HOST and SMTP_FROM_EMAIL are required in production.")
            app_url = urlparse(self.public_app_url)
            if app_url.scheme != "https" or not app_url.netloc:
                raise ValueError("PUBLIC_APP_URL must be an HTTPS URL in production.")
            if self.smtp_username and not self.smtp_password:
                raise ValueError("SMTP_PASSWORD is required when SMTP_USERNAME is set.")
        for key_name, key_value in (
            ("TIP_PII_ENCRYPTION_KEY", self.tip_pii_encryption_key),
            ("MFA_ENCRYPTION_KEY", self.mfa_encryption_key),
            ("AI_PROVIDER_ENCRYPTION_KEY", self.ai_provider_encryption_key),
            ("AI_TASK_ENCRYPTION_KEY", self.ai_task_encryption_key),
            ("NEWSLETTER_PII_ENCRYPTION_KEY", self.newsletter_pii_encryption_key),
            ("FEEDBACK_PII_ENCRYPTION_KEY", self.feedback_pii_encryption_key),
        ):
            if key_value:
                try:
                    Fernet(key_value.encode("utf-8"))
                except (ValueError, TypeError) as exc:
                    raise ValueError(f"{key_name} must be a valid Fernet key.") from exc
        return self

    @property
    def allowed_origins(self) -> list[str]:
        return [origin.strip() for origin in self.cors_origins.split(",") if origin.strip()]


@lru_cache
def get_settings() -> Settings:
    return Settings()


settings = get_settings()
