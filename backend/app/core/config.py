from functools import lru_cache
from pathlib import Path
from typing import Literal

from cryptography.fernet import Fernet
from pydantic import Field, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


ROOT_DIR = Path(__file__).resolve().parents[3]


class Settings(BaseSettings):
    """Application settings loaded from environment variables."""

    model_config = SettingsConfigDict(
        env_file=[str(ROOT_DIR / ".env"), ".env"],
        env_file_encoding="utf-8",
        extra="ignore",
        case_sensitive=False,
    )

    APP_NAME: str = "AI Connect"
    APP_ENV: Literal["development", "test", "staging", "production"] = "development"
    DEBUG: bool = True
    API_V1_PREFIX: str = "/api/v1"
    BACKEND_CORS_ORIGINS: list[str] = Field(
        default_factory=lambda: ["http://localhost:3000", "http://127.0.0.1:3000"]
    )
    PUBLIC_BASE_URL: str = "http://localhost:8000"

    # Security
    JWT_SECRET_KEY: str = "dev-only-insecure-secret-change-in-production-64-bytes-minimum"
    JWT_ALGORITHM: str = "HS256"
    ACCESS_TOKEN_EXPIRE_MINUTES: int = 30
    REFRESH_TOKEN_EXPIRE_DAYS: int = 7
    ENCRYPTION_KEY: str = ""
    RATE_LIMIT_REQUESTS_PER_MINUTE: int = 60
    AUTH_RATE_LIMIT_PER_MINUTE: int = 20

    # Database & Cache
    DATABASE_URL: str = "sqlite+aiosqlite:///./ai_connect_dev.db"
    REDIS_URL: str = ""

    # AI Engine (Gemini)
    GEMINI_API_KEY: str = ""
    GEMINI_MODEL: str = "gemini-2.5-flash"
    GEMINI_EMBEDDING_MODEL: str = "text-embedding-004"

    # Official Meta WhatsApp Business Cloud API
    WHATSAPP_ACCESS_TOKEN: str = ""
    WHATSAPP_PHONE_NUMBER_ID: str = ""
    WHATSAPP_BUSINESS_ACCOUNT_ID: str = ""
    WHATSAPP_VERIFY_TOKEN: str = ""
    WHATSAPP_APP_SECRET: str = ""

    # Voice Calling Provider (Twilio or Exotel)
    VOICE_PROVIDER: Literal["twilio", "exotel"] = "twilio"
    TWILIO_ACCOUNT_SID: str = ""
    TWILIO_AUTH_TOKEN: str = ""
    TWILIO_PHONE_NUMBER: str = ""
    EXOTEL_SID: str = ""
    EXOTEL_API_KEY: str = ""
    EXOTEL_API_TOKEN: str = ""
    EXOTEL_CALLER_ID: str = ""

    @model_validator(mode="after")
    def validate_security_settings(self) -> "Settings":
        if self.APP_ENV in {"staging", "production"}:
            if (
                not self.JWT_SECRET_KEY
                or "CHANGE_ME" in self.JWT_SECRET_KEY
                or "dev-only" in self.JWT_SECRET_KEY
                or len(self.JWT_SECRET_KEY) < 32
            ):
                raise ValueError(
                    "JWT_SECRET_KEY must be a strong secret (>=32 chars) in staging/production."
                )
            if not self.ENCRYPTION_KEY or "CHANGE_ME" in self.ENCRYPTION_KEY:
                raise ValueError(
                    "ENCRYPTION_KEY must be a valid Fernet key in staging/production."
                )
        else:
            if not self.ENCRYPTION_KEY or "CHANGE_ME" in self.ENCRYPTION_KEY:
                self.ENCRYPTION_KEY = Fernet.generate_key().decode("utf-8")
        return self

    def integration_readiness(self) -> dict[str, str]:
        """Report honest configuration state for external integrations."""
        gemini_ready = bool(self.GEMINI_API_KEY.strip())
        whatsapp_ready = bool(
            self.WHATSAPP_ACCESS_TOKEN.strip()
            and self.WHATSAPP_PHONE_NUMBER_ID.strip()
            and self.WHATSAPP_VERIFY_TOKEN.strip()
        )
        if self.VOICE_PROVIDER == "twilio":
            voice_ready = bool(self.TWILIO_ACCOUNT_SID.strip() and self.TWILIO_AUTH_TOKEN.strip())
        else:
            voice_ready = bool(self.EXOTEL_SID.strip() and self.EXOTEL_API_KEY.strip())

        return {
            "gemini": "configured" if gemini_ready else "awaiting_configuration",
            "whatsapp": "configured" if whatsapp_ready else "awaiting_configuration",
            "voice": "configured" if voice_ready else "awaiting_configuration",
        }


@lru_cache
def get_settings() -> Settings:
    return Settings()
