"""Environment-based application configuration."""

from functools import lru_cache
from pathlib import Path

from pydantic import Field, SecretStr
from pydantic_settings import BaseSettings, SettingsConfigDict
from sqlalchemy.engine import make_url

from app.core.logging import redact_secrets

PROJECT_ROOT = Path(__file__).resolve().parents[3]
DEFAULT_SQLITE_PATH = (PROJECT_ROOT / "backend" / "pipelinemind.db").as_posix()


class Settings(BaseSettings):
    """Typed application settings loaded from environment variables or .env."""

    model_config = SettingsConfigDict(
        env_file=(str(PROJECT_ROOT / ".env"), ".env"),
        env_file_encoding="utf-8",
        extra="ignore",
        case_sensitive=False,
    )

    app_name: str = Field(default="PipelineMind AI")
    app_env: str = Field(default="development")
    log_level: str = Field(default="INFO")
    api_host: str = Field(default="127.0.0.1")
    api_port: int = Field(default=8000)
    cors_origins: str = Field(default="http://localhost:5173,http://127.0.0.1:5173")

    # Modular relational DB: SQLite for zero-friction MVP; swap to postgresql+psycopg://... in .env
    database_url: str = Field(default=f"sqlite:///{DEFAULT_SQLITE_PATH}")

    # Hindsight Persistent Memory
    hindsight_base_url: str = Field(default="https://api.hindsight.ai")
    hindsight_api_key: SecretStr | None = Field(default=None)
    hindsight_bank_id: str = Field(default="pipelinemind-mvp")

    # Configurable LLM Provider (Groq preferred, deterministic fallback when key absent)
    llm_provider: str = Field(default="groq")
    groq_api_key: SecretStr | None = Field(default=None)
    llm_model: str = Field(default="openai/gpt-oss-120b")
    llm_base_url: str = Field(default="https://api.groq.com/openai/v1")

    # Band AI Collaboration
    band_agent_id: str | None = Field(default=None)
    band_api_key: SecretStr | None = Field(default=None)
    band_room_id: str | None = Field(default=None)
    band_ws_url: str | None = Field(default=None)
    band_rest_url: str | None = Field(default=None)
    pipelinemind_backend_url: str = Field(default="http://127.0.0.1:8000")

    @property
    def cors_origin_list(self) -> list[str]:
        """Return parsed list of allowed CORS origins."""
        return [origin.strip() for origin in self.cors_origins.split(",") if origin.strip()]

    @property
    def masked_database_url(self) -> str:
        """Return the database URL with any password redacted for safe logging."""
        try:
            return make_url(self.database_url).render_as_string(hide_password=True)
        except Exception:
            return redact_secrets(self.database_url)


@lru_cache
def get_settings() -> Settings:
    """Return cached application settings instance."""
    return Settings()
