from functools import lru_cache
from typing import Literal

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
        return self

    @property
    def allowed_origins(self) -> list[str]:
        return [origin.strip() for origin in self.cors_origins.split(",") if origin.strip()]


@lru_cache
def get_settings() -> Settings:
    return Settings()


settings = get_settings()
