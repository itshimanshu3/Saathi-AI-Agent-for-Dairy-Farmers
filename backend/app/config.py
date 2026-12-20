"""Application settings, loaded from environment variables and an optional .env file."""

from __future__ import annotations

import secrets
from functools import lru_cache
from pathlib import Path
from zoneinfo import ZoneInfo

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict

BACKEND_DIR = Path(__file__).resolve().parent.parent
DATA_DIR = BACKEND_DIR / "data"

_DEV_SECRET = "dev-only-insecure-secret-change-me"  # noqa: S105 - refused when APP_ENV=production


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=(BACKEND_DIR.parent / ".env", BACKEND_DIR / ".env"),
        env_file_encoding="utf-8",
        env_ignore_empty=True,  # "SECRET_KEY=" in .env means "use the default", never an empty secret
        extra="ignore",
    )

    # --- core -------------------------------------------------------------
    app_env: str = Field("development", description="development | production | test")
    app_name: str = "Dairy Farm Agent"
    secret_key: str = _DEV_SECRET
    access_token_minutes: int = 60 * 24 * 7
    database_url: str = f"sqlite:///{(DATA_DIR / 'dairy.db').as_posix()}"
    timezone: str = "Asia/Kolkata"
    cors_origins: str = "http://localhost:5173,http://127.0.0.1:5173"
    frontend_dist: str = str(BACKEND_DIR.parent / "frontend" / "dist")
    log_level: str = "INFO"

    # --- LLM --------------------------------------------------------------
    llm_provider: str = Field("auto", description="auto | groq | offline")
    groq_api_key: str | None = None
    groq_model: str = "openai/gpt-oss-120b"
    groq_base_url: str = "https://api.groq.com/openai/v1"
    llm_effort: str = Field("medium", description="reasoning effort for gpt-oss models: low | medium | high")
    llm_max_tool_rounds: int = 6

    # --- RAG --------------------------------------------------------------
    vector_store: str = Field("auto", description="auto | chroma | numpy")
    embedding_backend: str = Field("auto", description="auto | sentence-transformers | lsa")
    sentence_model: str = "sentence-transformers/paraphrase-multilingual-MiniLM-L12-v2"
    rag_index_dir: str = str(DATA_DIR / "index")
    knowledge_dir: str = str(DATA_DIR / "knowledge")

    # --- scheduler --------------------------------------------------------
    scheduler_enabled: bool = True
    morning_digest_hour: int = 6
    morning_digest_minute: int = 0

    # --- weather ----------------------------------------------------------
    weather_provider: str = Field("auto", description="auto | open-meteo | mock")
    weather_timeout_s: float = 6.0

    # --- speech / image ---------------------------------------------------
    stt_provider: str = Field("none", description="none | faster-whisper")
    whisper_model: str = "small"
    image_model_path: str = str(DATA_DIR / "models" / "skin_lesion.onnx")

    # --- channels ---------------------------------------------------------
    telegram_bot_token: str | None = None
    telegram_webhook_secret: str = "change-me-telegram"  # noqa: S105 - placeholder; refused in production
    whatsapp_token: str | None = None
    whatsapp_phone_number_id: str | None = None
    whatsapp_verify_token: str = "change-me-whatsapp"  # noqa: S105 - placeholder; refused in production
    whatsapp_app_secret: str | None = None  # Meta app secret: proves each webhook call really came from Meta
    whatsapp_api_version: str = "v26.0"
    whatsapp_display_number: str | None = None  # the business number farmers message, shown in Settings

    # --- MCP --------------------------------------------------------------
    mcp_farmer_phone: str | None = None
    demo_password: str | None = None

    @property
    def tz(self) -> ZoneInfo:
        return ZoneInfo(self.timezone)

    @property
    def cors_origin_list(self) -> list[str]:
        return [o.strip() for o in self.cors_origins.split(",") if o.strip()]

    @property
    def is_production(self) -> bool:
        return self.app_env == "production"

    def effective_secret(self) -> str:
        if self.is_production and self.secret_key == _DEV_SECRET:
            raise RuntimeError("SECRET_KEY must be set in production")
        return self.secret_key

    def resolved_llm_provider(self) -> str:
        """Which supervisor brain to use.

        * ``offline`` - always the rule-based brain.
        * ``groq`` - a Groq-hosted model (needs GROQ_API_KEY). Runtime auth/network/quota
          failures fall back to the offline brain for that turn.
        * ``auto`` (and any other value, e.g. an old ``anthropic``) - Groq when GROQ_API_KEY
          is set, else offline.
        """
        provider = self.llm_provider.strip().lower()
        if provider == "offline":
            return "offline"
        if provider == "groq":
            return "groq"
        return "groq" if self.groq_api_key else "offline"


@lru_cache
def get_settings() -> Settings:
    return Settings()


def new_secret() -> str:
    return secrets.token_urlsafe(48)
