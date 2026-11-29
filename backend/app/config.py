"""Environment-backed application settings."""

from functools import cached_property
from typing import Literal

from pydantic import Field, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=".env",
        env_prefix="FOCUSFLOW_",
        extra="ignore",
    )

    app_name: str = "FocusFlow AI API"
    environment: Literal["development", "test", "production"] = "development"
    database_url: str = "sqlite:///./focusflow.db"
    cors_origins: str = "http://127.0.0.1:5173,http://localhost:5173"
    session_lifetime_seconds: int = Field(default=604_800, ge=300, le=2_592_000)
    session_cookie_name: str = "focusflow_session"
    csrf_cookie_name: str = "focusflow_csrf"
    cookie_secure: bool | None = None
    cookie_samesite: Literal["lax", "strict", "none"] = "lax"
    max_request_body_bytes: int = Field(default=16_384, ge=1_024, le=1_048_576)
    ai_provider: Literal["disabled", "ollama"] = "disabled"
    ai_timeout_seconds: float = Field(default=30.0, ge=1.0, le=120.0)
    ai_rate_limit_requests: int = Field(default=5, ge=1, le=100)
    ai_rate_limit_window_seconds: int = Field(default=60, ge=10, le=3_600)
    ollama_base_url: str = "http://127.0.0.1:11434"
    ollama_model: str = "qwen2.5:3b"
    auth_rate_limit_attempts: int = Field(default=10, ge=1, le=100)
    auth_rate_limit_window_seconds: int = Field(default=60, ge=10, le=3_600)
    planning_token_secret: str | None = None
    planning_token_lifetime_seconds: int = Field(default=1_800, ge=60, le=86_400)

    @cached_property
    def allowed_origins(self) -> list[str]:
        return [origin.strip() for origin in self.cors_origins.split(",") if origin.strip()]

    @property
    def secure_cookies(self) -> bool:
        if self.cookie_secure is not None:
            return self.cookie_secure
        return self.environment == "production"

    @model_validator(mode="after")
    def validate_browser_security(self) -> "Settings":
        if "*" in self.allowed_origins:
            raise ValueError("Credentialed CORS requires explicit origins.")
        if self.environment == "production" and not self.secure_cookies:
            raise ValueError("Production requires Secure authentication cookies.")
        if self.cookie_samesite == "none" and not self.secure_cookies:
            raise ValueError("SameSite=None requires Secure cookies.")
        if self.environment == "production" and (
            self.planning_token_secret is None or len(self.planning_token_secret) < 32
        ):
            raise ValueError("Production requires a planning token secret of at least 32 characters.")
        return self


settings = Settings()
